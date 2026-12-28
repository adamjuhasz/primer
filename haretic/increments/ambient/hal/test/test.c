#include <hardware/camera3.h>
#include <vndk/hardware_buffer.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

_Static_assert(sizeof(camera_module_t) == 344, "camera ABI");
extern camera_module_t HMI;

enum { W = 320, H = 240, PAD = 13 };
static int parked = 1, override_ok = 1, fail_lock, fail_unlock;
static int live_buffers;
int test_park(void) { return parked; }
int test_override(void) { return override_ok; }

struct AHardwareBuffer {
    native_handle_t handle;
    AHardwareBuffer_Desc desc;
    AHardwareBuffer_Planes planes;
    int refs, locked;
    uint8_t *storage;
};

int AHardwareBuffer_allocate(const AHardwareBuffer_Desc *desc, AHardwareBuffer **out) {
    AHardwareBuffer *b = calloc(1, sizeof(*b));
    assert(b && desc->width > 0 && desc->width <= 4096 && desc->height > 0 && desc->height <= 4096);
    b->desc = *desc;
    b->handle.version = sizeof(native_handle_t);
    b->refs = 1;
    ++live_buffers;
    uint32_t ystride = desc->width + PAD;
    uint32_t uvstride = desc->width + 2 * PAD;
    size_t n = ystride * desc->height;
    b->storage = malloc(n + uvstride * desc->height);
    assert(b->storage);
    memset(b->storage, 0xa5, n + uvstride * desc->height);
    b->planes = (AHardwareBuffer_Planes){.planeCount = 3, .planes = {
        {b->storage, 1, ystride}, {b->storage + n, 2, uvstride}, {b->storage + n + 1, 2, uvstride}
    }};
    *out = b;
    return 0;
}

const native_handle_t *AHardwareBuffer_getNativeHandle(const AHardwareBuffer *b) {
    return &b->handle;
}

int AHardwareBuffer_createFromHandle(const AHardwareBuffer_Desc *desc, const native_handle_t *handle,
                                    int32_t method, AHardwareBuffer **out) {
    AHardwareBuffer *b = (AHardwareBuffer *)handle;
    assert(method == AHARDWAREBUFFER_CREATE_FROM_HANDLE_METHOD_CLONE);
    if (desc->width != b->desc.width || desc->height != b->desc.height) return -EINVAL;
    ++b->refs;
    *out = b;
    return 0;
}

void AHardwareBuffer_describe(const AHardwareBuffer *b, AHardwareBuffer_Desc *desc) {
    *desc = b->desc;
}

void AHardwareBuffer_release(AHardwareBuffer *b) {
    assert(b->refs > 0 && !b->locked);
    if (--b->refs == 0) {
        free(b->storage);
        free(b);
        --live_buffers;
    }
}

int AHardwareBuffer_lockPlanes(AHardwareBuffer *b, uint64_t usage, int32_t fence,
                              const ARect *rect, AHardwareBuffer_Planes *out) {
    (void)usage;
    (void)rect;
    assert(!b->locked && fence == -1);
    if (fail_lock) return -EIO;
    b->locked = 1;
    *out = b->planes;
    return 0;
}

int AHardwareBuffer_unlock(AHardwareBuffer *b, int32_t *fence) {
    assert(b->locked);
    b->locked = 0;
    if (fence) *fence = -1;
    return fail_unlock ? -EIO : 0;
}

static void fill_pattern(AHardwareBuffer *b, int reverse) {
    unsigned w = b->desc.width, h = b->desc.height;
    for (unsigned y = 0; y < h; ++y) {
        for (unsigned x = 0; x < w; ++x) {
            b->storage[y * (w + PAD) + x] = (x < w / 2) ^ reverse ? 16 : 234;
        }
    }
    // The private chroma varies with the input, but output chroma must be neutral.
    memset(b->storage + (w + PAD) * h, reverse ? 9 : 241, (w + 2 * PAD) * h);
}

static void check_scalar(const AHardwareBuffer *b) {
    for (int plane = 0; plane < 3; ++plane) {
        AHardwareBuffer_Plane p = b->planes.planes[plane];
        unsigned width = plane ? W / 2 : W, height = plane ? H / 2 : H;
        for (unsigned y = 0; y < height; ++y) {
            uint8_t *row = (uint8_t *)p.data + y * p.rowStride;
            for (unsigned x = 0; x < width; ++x) {
                assert(row[x * p.pixelStride] == (plane ? 128 : 125));
            }
        }
    }
}

// A small in-memory metadata store for the tags exercised by this fixture.
struct camera_metadata {
    size_t count, capacity, data_count, data_capacity;
    camera_metadata_entry_t entries[];
};

camera_metadata_t *allocate_camera_metadata(size_t count, size_t data) {
    camera_metadata_t *m = calloc(1, sizeof(*m) + count * sizeof(*m->entries));
    assert(m);
    m->capacity = count;
    m->data_capacity = data;
    return m;
}

size_t get_camera_metadata_entry_count(const camera_metadata_t *m) { return m->count; }
size_t get_camera_metadata_data_count(const camera_metadata_t *m) { return m->data_count; }

void free_camera_metadata(camera_metadata_t *m) {
    if (!m) return;
    for (size_t i = 0; i < m->count; ++i) free(m->entries[i].data.u8);
    free(m);
}

static size_t tag_size(uint32_t tag) {
    switch (tag) {
    case ANDROID_SENSOR_TIMESTAMP:
    case ANDROID_SENSOR_EXPOSURE_TIME:
    case ANDROID_SENSOR_FRAME_DURATION:
    case ANDROID_SCALER_AVAILABLE_MIN_FRAME_DURATIONS:
    case ANDROID_SCALER_AVAILABLE_STALL_DURATIONS:
        return 8;
    case ANDROID_SCALER_AVAILABLE_STREAM_CONFIGURATIONS:
    case ANDROID_SENSOR_SENSITIVITY:
    case ANDROID_REQUEST_ID:
    case ANDROID_REQUEST_FRAME_COUNT:
    case ANDROID_REQUEST_AVAILABLE_REQUEST_KEYS:
    case ANDROID_REQUEST_AVAILABLE_RESULT_KEYS:
    case ANDROID_REQUEST_AVAILABLE_CHARACTERISTICS_KEYS:
        return 4;
    default:
        return 1;
    }
}

int update_camera_metadata_entry(camera_metadata_t *m, size_t index, const void *data,
                                 size_t count, camera_metadata_entry_t *updated) {
    if (index >= m->count) return -EINVAL;
    camera_metadata_entry_t *entry = &m->entries[index];
    size_t unit = tag_size(entry->tag), bytes = count * unit;
    size_t padded = bytes > 4 ? (bytes + 7) & ~(size_t)7 : 0;
    size_t old = entry->count * unit;
    size_t used = m->data_count - (old > 4 ? (old + 7) & ~(size_t)7 : 0);
    if (used + padded > m->data_capacity) return -ENOMEM;
    uint8_t *copy = malloc(bytes ? bytes : 1);
    assert(copy);
    if (bytes) memcpy(copy, data, bytes);
    free(entry->data.u8);
    entry->data.u8 = copy;
    entry->type = unit == 8 ? TYPE_INT64 : unit == 4 ? TYPE_INT32 : TYPE_BYTE;
    entry->count = count;
    m->data_count = used + padded;
    if (updated) *updated = *entry;
    return 0;
}

int add_camera_metadata_entry(camera_metadata_t *m, uint32_t tag, const void *data, size_t count) {
    if (m->count == m->capacity) return -ENOMEM;
    size_t index = m->count++;
    m->entries[index] = (camera_metadata_entry_t){.index = index, .tag = tag};
    int error = update_camera_metadata_entry(m, index, data, count, NULL);
    if (error) --m->count;
    return error;
}

int append_camera_metadata(camera_metadata_t *dest, const camera_metadata_t *src) {
    for (size_t i = 0; i < src->count; ++i) {
        camera_metadata_entry_t e = src->entries[i];
        int error = add_camera_metadata_entry(dest, e.tag, e.data.u8, e.count);
        if (error) return error;
    }
    return 0;
}

int sort_camera_metadata(camera_metadata_t *m) {
    // Lookup is linear, so storage order is immaterial to the fake.
    (void)m;
    return 0;
}

int find_camera_metadata_ro_entry(const camera_metadata_t *m, uint32_t tag, camera_metadata_ro_entry_t *out) {
    for (size_t i = 0; i < m->count; ++i) {
        camera_metadata_entry_t e = m->entries[i];
        if (e.tag == tag) {
            *out = (camera_metadata_ro_entry_t){.index = i, .tag = tag, .type = e.type,
                                               .count = e.count, .data.u8 = e.data.u8};
            return 0;
        }
    }
    return -ENOENT;
}

static camera_metadata_t *characteristics, *settings, *result_metadata;
static const camera3_callback_ops_t *callbacks;
static camera3_stream_t *private_stream;
static camera3_stream_buffer_t pending;
static uint32_t frame;
static int initialized, opened, requests, flushes, defer_result, fail_request, fail_capture;
static int shutter_count, error_count, results, last_status, release_fence;
static buffer_handle_t public_handle, private_handle;

static int fake_init(void) { initialized = 1; return 0; }
static int fake_count(void) { return 1; }
static int fake_callbacks(const camera_module_callbacks_t *cb) { assert(cb); return 0; }

static int fake_info(int id, camera_info_t *info) {
    if (id != 0) return -EINVAL;
    *info = (camera_info_t){.facing = CAMERA_FACING_BACK, .orientation = 90,
                           .device_version = CAMERA_DEVICE_API_VERSION_3_3,
                           .static_camera_characteristics = characteristics};
    return 0;
}

static int fake_initialize(const camera3_device_t *dev, const camera3_callback_ops_t *cb) {
    assert(dev && cb);
    callbacks = cb;
    return 0;
}

static int fake_configure(const camera3_device_t *dev, camera3_stream_configuration_t *config) {
    assert(dev && config->num_streams == 1);
    private_stream = config->streams[0];
    assert(private_stream->width == W && private_stream->height == H);
    assert(private_stream->format == HAL_PIXEL_FORMAT_YCbCr_420_888);
    private_stream->usage |= GRALLOC_USAGE_HW_CAMERA_WRITE;
    private_stream->max_buffers = 1;
    return 0;
}

static const camera_metadata_t *fake_settings(const camera3_device_t *dev, int type) {
    assert(dev && type == CAMERA3_TEMPLATE_PREVIEW);
    return settings;
}

static void finish_capture(void) {
    assert(pending.buffer);
    camera3_notify_msg_t notice = {.type = CAMERA3_MSG_SHUTTER,
        .message.shutter = {.frame_number = frame, .timestamp = 1000000000}};
    callbacks->notify(callbacks, &notice);
    if (fail_capture) {
        camera3_notify_msg_t failure = {.type = CAMERA3_MSG_ERROR,
            .message.error = {.frame_number = frame, .error_code = CAMERA3_MSG_ERROR_BUFFER,
                              .error_stream = private_stream}};
        callbacks->notify(callbacks, &failure);
    }
    pending.status = fail_capture ? CAMERA3_BUFFER_STATUS_ERROR : CAMERA3_BUFFER_STATUS_OK;
    camera3_capture_result_t result = {
        .frame_number = frame, .result = result_metadata, .partial_result = 1,
        .num_output_buffers = 1, .output_buffers = &pending
    };
    callbacks->process_capture_result(callbacks, &result);
    pending.buffer = NULL;
}

static int fake_request(const camera3_device_t *dev, camera3_capture_request_t *request) {
    assert(dev && !pending.buffer && request->num_output_buffers == 1);
    ++requests;
    if (fail_request) return -EIO;
    pending = request->output_buffers[0];
    assert(pending.stream == private_stream && *pending.buffer != public_handle);
    assert(pending.acquire_fence == -1 && request->settings == settings);
    private_handle = *pending.buffer;
    pending.buffer = &private_handle;
    frame = request->frame_number;
    fill_pattern((AHardwareBuffer *)*pending.buffer, frame & 1);
    if (!defer_result) finish_capture();
    return 0;
}

static int fake_flush(const camera3_device_t *dev) {
    assert(dev);
    ++flushes;
    if (pending.buffer) {
        fail_capture = 1;
        finish_capture();
        fail_capture = 0;
    }
    return 0;
}

static int fake_close(hw_device_t *device) {
    assert(device && opened && !pending.buffer);
    opened = 0;
    return 0;
}

static camera3_device_ops_t operations = {
    .initialize = fake_initialize, .configure_streams = fake_configure,
    .construct_default_request_settings = fake_settings, .process_capture_request = fake_request,
    .flush = fake_flush
};
static camera3_device_t device = {
    .common = {.tag = HARDWARE_DEVICE_TAG, .version = CAMERA_DEVICE_API_VERSION_3_3, .close = fake_close},
    .ops = &operations
};

static int fake_open(const hw_module_t *module, const char *id, hw_device_t **out) {
    assert(module && initialized && !opened && strcmp(id, "0") == 0);
    opened = 1;
    device.common.module = (hw_module_t *)module;
    *out = &device.common;
    return 0;
}

static hw_module_methods_t methods = {.open = fake_open};
static camera_module_t backend = {
    .common = {.tag = HARDWARE_MODULE_TAG, .module_api_version = CAMERA_MODULE_API_VERSION_2_4,
               .id = CAMERA_HARDWARE_MODULE_ID, .methods = &methods},
    .init = fake_init, .get_number_of_cameras = fake_count, .get_camera_info = fake_info,
    .set_callbacks = fake_callbacks
};

camera_module_t *test_backend(void) { return &backend; }

static void notify(const camera3_callback_ops_t *cb, const camera3_notify_msg_t *msg) {
    assert(cb && msg);
    if (msg->type == CAMERA3_MSG_SHUTTER) ++shutter_count;
    else {
        assert(msg->type == CAMERA3_MSG_ERROR);
        ++error_count;
    }
}

static camera3_stream_t stream = {
    .stream_type = CAMERA3_STREAM_OUTPUT, .width = W, .height = H,
    .format = HAL_PIXEL_FORMAT_YCbCr_420_888, .usage = GRALLOC_USAGE_SW_READ_OFTEN
};

static void capture(const camera3_callback_ops_t *cb, const camera3_capture_result_t *result) {
    assert(cb && result);
    if (result->result) {
        camera_metadata_ro_entry_t entry;
        assert(find_camera_metadata_ro_entry(result->result, ANDROID_STATISTICS_FACE_SCORES, &entry));
        assert(!find_camera_metadata_ro_entry(result->result, ANDROID_SENSOR_TIMESTAMP, &entry));
    }
    if (!result->num_output_buffers) return;
    assert(result->num_output_buffers == 1);
    const camera3_stream_buffer_t *buffer = result->output_buffers;
    assert(buffer->stream == &stream && *buffer->buffer == public_handle);
    assert(buffer->acquire_fence == -1);
    last_status = buffer->status;
    release_fence = buffer->release_fence;
    ++results;
}

static const camera3_callback_ops_t client = {.notify = notify, .process_capture_result = capture};
static const camera_module_callbacks_t module_callbacks = {0};

static void prepare_metadata(void) {
    characteristics = allocate_camera_metadata(4, 128);
    const int32_t keys[] = {ANDROID_SCALER_AVAILABLE_STREAM_CONFIGURATIONS};
    const int32_t formats[] = {35, W, H, 0};
    assert(!add_camera_metadata_entry(characteristics, ANDROID_REQUEST_AVAILABLE_CHARACTERISTICS_KEYS,
                                      keys, 1));
    assert(!add_camera_metadata_entry(characteristics, ANDROID_SCALER_AVAILABLE_STREAM_CONFIGURATIONS,
                                      formats, 4));
    settings = allocate_camera_metadata(1, 0);
    result_metadata = allocate_camera_metadata(4, 64);
    const int64_t time = 1000000000, exposure = 20000000;
    const int32_t sensitivity = 200;
    const uint8_t private_payload[] = {1, 2, 3, 4, 5};
    assert(!add_camera_metadata_entry(result_metadata, ANDROID_SENSOR_TIMESTAMP, &time, 1));
    assert(!add_camera_metadata_entry(result_metadata, ANDROID_SENSOR_EXPOSURE_TIME, &exposure, 1));
    assert(!add_camera_metadata_entry(result_metadata, ANDROID_SENSOR_SENSITIVITY, &sensitivity, 1));
    assert(!add_camera_metadata_entry(result_metadata, ANDROID_STATISTICS_FACE_SCORES,
                                      private_payload, sizeof(private_payload)));
}

static camera3_device_t *open_meter(void) {
    hw_device_t *raw = NULL;
    assert(!HMI.common.methods->open(&HMI.common, "0", &raw));
    camera3_device_t *dev = (camera3_device_t *)raw;
    assert(!dev->ops->initialize(dev, &client));
    return dev;
}

static void configure_meter(camera3_device_t *dev) {
    camera3_stream_t *streams[] = {&stream, &stream};
    camera3_stream_configuration_t config = {.num_streams = 2, .streams = streams};
    assert(dev->ops->configure_streams(dev, &config));
    config.num_streams = 1;
    stream.format = HAL_PIXEL_FORMAT_BLOB;
    assert(dev->ops->configure_streams(dev, &config));
    stream.format = HAL_PIXEL_FORMAT_YCbCr_420_888;
    stream.width = 640;
    assert(dev->ops->configure_streams(dev, &config));
    stream.width = W;
    parked = 0;
    assert(dev->ops->configure_streams(dev, &config));
    parked = 1;
    assert(!dev->ops->configure_streams(dev, &config));
    assert(stream.usage & AHARDWAREBUFFER_USAGE_CPU_WRITE_OFTEN);
    assert(stream.usage & AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN);
}

static void expect_error(int previous, int fence) {
    assert(results == previous + 1 && last_status == CAMERA3_BUFFER_STATUS_ERROR);
    assert(release_fence == fence);
}

int main(void) {
    prepare_metadata();
    override_ok = 0;
    assert(HMI.init());
    override_ok = 1;
    assert(!HMI.init() && !HMI.set_callbacks(&module_callbacks));
    assert(HMI.get_number_of_cameras() == 1);
    camera_info_t info;
    assert(HMI.get_camera_info(1, &info));
    assert(!HMI.get_camera_info(0, &info));
    camera_metadata_ro_entry_t entry;
    assert(!find_camera_metadata_ro_entry(info.static_camera_characteristics, ANDROID_INFO_VERSION, &entry));
    assert(!strcmp((const char *)entry.data.u8, "PrimerLightLab/1"));
    assert(find_camera_metadata_ro_entry(characteristics, ANDROID_INFO_VERSION, &entry));
    hw_device_t *raw = NULL;
    assert(HMI.common.methods->open(&HMI.common, "1", &raw));
    parked = 0;
    assert(HMI.common.methods->open(&HMI.common, "0", &raw));
    parked = 1;
    camera3_device_t *dev = open_meter();
    configure_meter(dev);
    AHardwareBuffer_Desc desc = {.width = W, .height = H, .layers = 1,
        .format = AHARDWAREBUFFER_FORMAT_Y8Cb8Cr8_420, .usage = stream.usage};
    AHardwareBuffer *public;
    assert(!AHardwareBuffer_allocate(&desc, &public));
    public_handle = AHardwareBuffer_getNativeHandle(public);
    camera3_stream_buffer_t output = {.stream = &stream, .buffer = &public_handle,
                                       .acquire_fence = -1, .release_fence = -1};
    camera3_capture_request_t request = {.frame_number = 1, .settings = characteristics,
        .num_output_buffers = 1, .output_buffers = &output};
    request.input_buffer = &output;
    assert(dev->ops->process_capture_request(dev, &request));
    request.input_buffer = NULL;
    override_ok = 0;
    assert(dev->ops->process_capture_request(dev, &request));
    override_ok = 1;
    assert(!requests);
    fail_request = 1;
    assert(dev->ops->process_capture_request(dev, &request));
    assert(!results);
    fail_request = 0;
    int pipefd[2];
    assert(!pipe(pipefd));
    assert(write(pipefd[1], "x", 1) == 1);
    output.acquire_fence = pipefd[0];
    defer_result = 1;
    assert(!dev->ops->process_capture_request(dev, &request));
    assert(!results && !shutter_count);
    assert(dev->ops->process_capture_request(dev, &request));
    finish_capture();
    assert(results == 1 && shutter_count == 1 && last_status == CAMERA3_BUFFER_STATUS_OK);
    assert(release_fence == -1 && close(pipefd[0]) == -1 && errno == EBADF);
    close(pipefd[1]);
    check_scalar(public);
    output.acquire_fence = -1;
    ++request.frame_number;
    defer_result = 0;
    assert(!dev->ops->process_capture_request(dev, &request));
    assert(results == 2 && last_status == CAMERA3_BUFFER_STATUS_OK);
    check_scalar(public);
    defer_result = 1;
    ++request.frame_number;
    assert(!dev->ops->process_capture_request(dev, &request));
    assert(!dev->ops->flush(dev) && flushes);
    expect_error(2, -1);
    assert(error_count);
    assert(!dev->common.close(&dev->common));
    assert(!opened && live_buffers == 1);

    dev = open_meter();
    configure_meter(dev);
    ++request.frame_number;
    assert(!pipe(pipefd));
    output.acquire_fence = pipefd[0];
    assert(!dev->ops->process_capture_request(dev, &request));
    parked = 0;
    finish_capture();
    expect_error(3, pipefd[0]);
    assert(!close(pipefd[0]) && !close(pipefd[1]));
    parked = 1;
    output.acquire_fence = -1;
    assert(!dev->common.close(&dev->common));

    dev = open_meter();
    configure_meter(dev);
    ++request.frame_number;
    assert(!dev->ops->process_capture_request(dev, &request));
    fail_lock = 1;
    finish_capture();
    expect_error(4, -1);
    fail_lock = 0;
    assert(!dev->common.close(&dev->common));

    dev = open_meter();
    configure_meter(dev);
    ++request.frame_number;
    assert(!dev->ops->process_capture_request(dev, &request));
    fail_unlock = 1;
    finish_capture();
    expect_error(5, -1);
    fail_unlock = 0;
    assert(!dev->common.close(&dev->common));

    dev = open_meter();
    configure_meter(dev);
    ++request.frame_number;
    assert(!pipe(pipefd));
    output.acquire_fence = pipefd[0];
    assert(!dev->ops->process_capture_request(dev, &request));
    memset(public->storage, 0xa5, (W + PAD) * H);
    finish_capture();
    expect_error(6, pipefd[0]);
    assert(public->storage[0] == 0xa5);
    output.acquire_fence = -1;
    assert(!close(pipefd[0]) && !close(pipefd[1]));
    assert(!dev->common.close(&dev->common));
    assert(!opened && live_buffers == 1);

    // A private fence can never become the client's release fence.
    dev = open_meter();
    configure_meter(dev);
    ++request.frame_number;
    assert(!pipe(pipefd));
    assert(write(pipefd[1], "x", 1) == 1);
    assert(!dev->ops->process_capture_request(dev, &request));
    pending.release_fence = pipefd[0];
    finish_capture();
    assert(results == 8 && last_status == CAMERA3_BUFFER_STATUS_OK && release_fence == -1);
    assert(close(pipefd[0]) == -1 && errno == EBADF);
    assert(!close(pipefd[1]));
    check_scalar(public);
    ++request.frame_number;
    assert(!dev->ops->process_capture_request(dev, &request));
    pending.buffer = &public_handle;
    finish_capture();
    expect_error(8, -1);
    ++request.frame_number;
    assert(dev->ops->process_capture_request(dev, &request));
    assert(!dev->common.close(&dev->common));
    assert(!opened && live_buffers == 1);
    // An unready private buffer must survive close without reuse until its
    // producer signals. Once signaled, a fresh session can reclaim it.
    dev = open_meter();
    configure_meter(dev);
    ++request.frame_number;
    assert(!pipe(pipefd));
    assert(!dev->ops->process_capture_request(dev, &request));
    pending.release_fence = pipefd[0];
    finish_capture();
    expect_error(9, -1);
    assert(!dev->common.close(&dev->common));
    assert(!opened && live_buffers == 2);
    assert(HMI.common.methods->open(&HMI.common, "0", &raw));
    assert(write(pipefd[1], "x", 1) == 1);
    dev = open_meter();
    assert(live_buffers == 1 && close(pipefd[0]) == -1 && errno == EBADF);
    assert(!close(pipefd[1]));
    assert(!dev->common.close(&dev->common));
    AHardwareBuffer_release(public);
    free_camera_metadata(result_metadata);
    free_camera_metadata(settings);
    free_camera_metadata(characteristics);
    assert(!live_buffers);
    puts("PASS_HOST: camera ABI, metadata, private buffers, scalar YUV, fences, flush");
    return 0;
}
