// Supervised Primer light experiment. Incompatible with ordinary photography.
// Only the pinned Haretic camera3 backend (one complete result per request).
// All physical output buffers are privately allocated here. Only a single
// full-frame mean and a small exposure/timing allowlist cross this boundary.
#include <hardware/camera3.h>
#include <vndk/hardware_buffer.h>
#include <system/camera_metadata.h>
#include <pthread.h>
#include <poll.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <stdint.h>
#include <stdbool.h>

#define WIDTH 320
#define HEIGHT 240
#define FORMAT AHARDWAREBUFFER_FORMAT_Y8Cb8Cr8_420
#define MAX_SLOTS 16
#define N(a) (sizeof(a)/sizeof((a)[0]))
#define READ_CPU AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN
#define WRITE_CPU AHARDWAREBUFFER_USAGE_CPU_WRITE_OFTEN

#ifdef METER_TEST
extern camera_module_t *test_backend(void);
extern int test_park(void);
extern int test_override(void);
#define load_module test_backend
#define at_rest test_park
#define default_park test_override
#else
#include <dlfcn.h>
#include <fcntl.h>
#include <sys/system_properties.h>

static camera_module_t *load_module(void) {
    void *handle = dlopen("/vendor/lib64/hw/libprimer_meter_backend.so", RTLD_NOW | RTLD_LOCAL);
    if (!handle) return NULL;
    camera_module_t *module = dlsym(handle, HAL_MODULE_INFO_SYM_AS_STR);
    if (module) module->common.dso = handle;
    return module;
}

static int default_park(void) {
    char value[PROP_VALUE_MAX] = {0};
    return __system_property_get("persist.sys.r1.camera.park", value) == 0 ||
           strcmp(value, "90") == 0;
}

// A software estimate only. An adult must independently check the cover.
static int at_rest(void) {
    char angle[12];
    int fd = open("/sys/devices/platform/stepper-motor/orientation", O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    ssize_t count = read(fd, angle, sizeof(angle));
    close(fd);
    return count == 3 && !memcmp(angle, "90\n", 3);
}
#endif

static int parked(void) { return default_park() && at_rest(); }

static camera_module_t *backend;
static pthread_mutex_t module_lock = PTHREAD_MUTEX_INITIALIZER;
static camera_metadata_t *marked;
static camera3_device_t *sensor;
static camera3_device_t device;
static const camera3_callback_ops_t *client;
static camera3_stream_t *output;
static const camera_metadata_t *preview;

static int init(void) {
    if (!default_park()) return -ENODEV;
    if (backend) return 0;
    camera_module_t *m = load_module();
    if (!m || m->common.tag != HARDWARE_MODULE_TAG ||
        m->common.module_api_version != CAMERA_MODULE_API_VERSION_2_4 ||
        !m->common.id || strcmp(m->common.id, CAMERA_HARDWARE_MODULE_ID) ||
        !m->init || !m->get_number_of_cameras || !m->get_camera_info ||
        !m->set_callbacks || !m->common.methods || !m->common.methods->open ||
        m->init()) return -ENODEV;
    backend = m;
    return 0;
}

static int count(void) {
    return backend && backend->get_number_of_cameras() == 1 ? 1 : 0;
}

static int callbacks(const camera_module_callbacks_t *cb) {
    return backend && cb ? backend->set_callbacks(cb) : -EINVAL;
}

// Publish an unambiguous Camera2 characteristic before anyone opens it.
// A process-lifetime copy avoids mutating the vendor's static metadata.
static camera_metadata_t *mark(const camera_metadata_t *src) {
    const char version[] = "PrimerLightLab/1";
    camera_metadata_ro_entry_t e;
    int32_t keys[1025];
    if (!src || find_camera_metadata_ro_entry(src, ANDROID_REQUEST_AVAILABLE_CHARACTERISTICS_KEYS, &e)
        || e.type != TYPE_INT32 || !e.count || e.count >= N(keys)) return NULL;
    size_t size = e.count;
    size_t index = e.index;
    memcpy(keys, e.data.i32, size * sizeof(*keys));
    size_t i = 0;
    while (i < size && keys[i] != ANDROID_INFO_VERSION) ++i;
    if (i == size) keys[size++] = ANDROID_INFO_VERSION;
    camera_metadata_t *m = allocate_camera_metadata(get_camera_metadata_entry_count(src) + 2,
        get_camera_metadata_data_count(src) + sizeof(keys) + 64);
    if (!m) return NULL;
    if (append_camera_metadata(m, src) ||
        update_camera_metadata_entry(m, index, keys, size, NULL) ||
        (find_camera_metadata_ro_entry(m, ANDROID_INFO_VERSION, &e)
            ? add_camera_metadata_entry(m, ANDROID_INFO_VERSION, version, sizeof(version))
            : update_camera_metadata_entry(m, e.index, version, sizeof(version), NULL)) ||
        sort_camera_metadata(m)) {
        free_camera_metadata(m);
        return NULL;
    }
    return m;
}

static int info(int id, struct camera_info *out) {
    if (id || !out || count() != 1 || backend->get_camera_info(0, out) ||
        out->device_version != CAMERA_DEVICE_API_VERSION_3_3 || out->facing != CAMERA_FACING_BACK)
        return -EINVAL;
    pthread_mutex_lock(&module_lock);
    if (!marked) marked = mark(out->static_camera_characteristics);
    out->static_camera_characteristics = marked;
    pthread_mutex_unlock(&module_lock);
    return out->static_camera_characteristics ? 0 : -ENODEV;
}

typedef struct {
    AHardwareBuffer *private;
    buffer_handle_t handle;
    camera3_stream_buffer_t destination;
    uint32_t frame;
    bool busy;
    bool returning;
    bool quarantined;
    int fence;
} Slot;

// HAL3 serializes configure, submission and close. Results run on the
// backend worker. Do not hold this lock over any call into either side.
static pthread_mutex_t queue_lock = PTHREAD_MUTEX_INITIALIZER;
static Slot slots[MAX_SLOTS];
static bool failed;
static bool ready(int fd);

// Retain backing memory if a producer is still using it. Refuse another
// session until every timed-out fence signals. At most MAX_SLOTS can exist.
static bool clear_pool(void) {
    bool cleared = true;
    for (size_t i = 0; i < N(slots); i++) {
        if (slots[i].quarantined) {
            if (!ready(slots[i].fence)) {
                cleared = false;
                continue;
            }
            close(slots[i].fence);
        }
        if (slots[i].private) AHardwareBuffer_release(slots[i].private);
        memset(&slots[i], 0, sizeof(Slot));
    }
    output = NULL;
    preview = NULL;
    return cleared;
}

static int configure(const camera3_device_t *d, camera3_stream_configuration_t *c) {
    if (d != &device || !sensor || !client || !parked() || !c || c->num_streams != 1 ||
        !c->streams || !c->streams[0] || c->operation_mode != CAMERA3_STREAM_CONFIGURATION_NORMAL_MODE)
        return -EINVAL;
    camera3_stream_t *s = c->streams[0];
    if (s->stream_type != CAMERA3_STREAM_OUTPUT || s->width != WIDTH || s->height != HEIGHT ||
        s->format != FORMAT || s->rotation || (s->usage & AHARDWAREBUFFER_USAGE_PROTECTED_CONTENT))
        return -EINVAL;
    pthread_mutex_lock(&queue_lock);
    bool busy = failed;
    for (size_t i = 0; i < N(slots); i++) busy |= slots[i].busy;
    pthread_mutex_unlock(&queue_lock);
    if (busy) return -EBUSY;
    if (!clear_pool()) return -EBUSY;
    camera3_stream_configuration_t config = {.num_streams = 1, .streams = &s};
    s->usage |= READ_CPU | WRITE_CPU;
    int rc = sensor->ops->configure_streams(sensor, &config);
    if (rc) return rc;
    if (!parked() || s->max_buffers == 0 || s->max_buffers > MAX_SLOTS ||
        s->format != FORMAT || s->width != WIDTH || s->height != HEIGHT) return -ENODEV;
    s->usage |= READ_CPU | WRITE_CPU;
    preview = sensor->ops->construct_default_request_settings(sensor, CAMERA3_TEMPLATE_PREVIEW);
    if (!preview) return -ENODEV;
    output = s;
    return 0;
}

static int request(const camera3_device_t *d, camera3_capture_request_t *r) {
    if (d != &device || !sensor || !client || !output || !r || !parked() ||
        r->input_buffer || r->num_output_buffers != 1 || !r->output_buffers ||
        r->output_buffers->stream != output || !r->output_buffers->buffer ||
        !*r->output_buffers->buffer || r->output_buffers->status != CAMERA3_BUFFER_STATUS_OK ||
        r->output_buffers->acquire_fence < -1)
        return -EINVAL;
    Slot *slot = NULL;
    pthread_mutex_lock(&queue_lock);
    for (size_t i = 0; i < N(slots); i++) {
        if (slots[i].busy && slots[i].frame == r->frame_number) {
            slot = NULL;
            break;
        }
        if (!slot && !slots[i].busy) slot = &slots[i];
    }
    if (failed || !slot) {
        pthread_mutex_unlock(&queue_lock);
        return -ENODEV;
    }
    slot->frame = r->frame_number;
    slot->destination = r->output_buffers[0];
    slot->busy = true;
    pthread_mutex_unlock(&queue_lock);
    // Gralloc-owned buffers never shared with any client.
    int rc = -ENOMEM;
    if (!slot->private) {
        const AHardwareBuffer_Desc desc = {.width = WIDTH, .height = HEIGHT, .layers = 1,
            .format = FORMAT, .usage = READ_CPU | WRITE_CPU | AHARDWAREBUFFER_USAGE_CAMERA_WRITE};
        if (AHardwareBuffer_allocate(&desc, &slot->private) != 0) goto reject;
        slot->handle = AHardwareBuffer_getNativeHandle(slot->private);
    }
    if (!slot->handle) goto reject;
    camera3_stream_buffer_t internal = {.stream = output, .buffer = &slot->handle,
        .acquire_fence = -1, .release_fence = -1, .status = CAMERA3_BUFFER_STATUS_OK};
    // No crop, region controls, flash or raw extraction via user settings.
    camera3_capture_request_t fixed = {.frame_number = r->frame_number, .settings = preview,
        .num_output_buffers = 1, .output_buffers = &internal};
    rc = sensor->ops->process_capture_request(sensor, &fixed);
    if (!rc) return 0;
reject:
    pthread_mutex_lock(&queue_lock);
    slot->busy = false;
    pthread_mutex_unlock(&queue_lock);
    return rc;
}

static bool plane_ok(AHardwareBuffer_Plane p, unsigned cols) {
    return p.data && p.pixelStride >= 1 && p.pixelStride <= 4 &&
           p.rowStride >= (cols - 1) * p.pixelStride + 1 && p.rowStride <= 8192;
}

static int mean(AHardwareBuffer *backing) {
    AHardwareBuffer_Planes image = {0};
    if (AHardwareBuffer_lockPlanes(backing, READ_CPU, -1, NULL, &image)) return -1;
    int level = -1;
    if (image.planeCount == 3 && plane_ok(image.planes[0], WIDTH)) {
        AHardwareBuffer_Plane y = image.planes[0];
        unsigned sum = 0;
        for (unsigned row = 0; row < HEIGHT; row++) {
            const uint8_t *line = (const uint8_t *)y.data + row * y.rowStride;
            for (unsigned x = 0; x < WIDTH; x++) sum += line[x * y.pixelStride];
        }
        level = (int)((sum + WIDTH * HEIGHT / 2) / (WIDTH * HEIGHT));
        if (level < 16) level = 16;
        if (level > 235) level = 235;
    }
    return AHardwareBuffer_unlock(backing, NULL) ? -1 : level;
}

static bool fill(AHardwareBuffer *public, int level) {
    AHardwareBuffer_Planes image = {0};
    if (AHardwareBuffer_lockPlanes(public, WRITE_CPU, -1, NULL, &image)) return false;
    bool ok = image.planeCount == 3;
    for (unsigned i = 0; ok && i < 3; i++) {
        AHardwareBuffer_Plane p = image.planes[i];
        unsigned cols = i ? WIDTH / 2 : WIDTH;
        unsigned rows = i ? HEIGHT / 2 : HEIGHT;
        ok = plane_ok(p, cols);
        if (!ok) break;
        for (unsigned r = 0; r < rows; r++) {
            uint8_t *line = (uint8_t *)p.data + r * p.rowStride;
            for (unsigned x = 0; x < cols; x++) line[x * p.pixelStride] = i ? 128 : level;
        }
    }
    return !AHardwareBuffer_unlock(public, NULL) && ok;
}

static bool ready(int fd) {
    if (fd == -1) return true;
    struct pollfd fence = {.fd = fd, .events = POLLIN};
    return fd >= 0 && poll(&fence, 1, 250) == 1 && fence.revents == POLLIN;
}

static bool deliver(Slot *s) {
    int level = mean(s->private);
    if (level < 0 || !parked() || !ready(s->destination.acquire_fence)) return false;
    AHardwareBuffer_Desc desc;
    AHardwareBuffer_describe(s->private, &desc);
    AHardwareBuffer *dest = NULL;
    if (AHardwareBuffer_createFromHandle(&desc, *s->destination.buffer,
        AHARDWAREBUFFER_CREATE_FROM_HANDLE_METHOD_CLONE, &dest)) return false;
    bool ok = fill(dest, level);
    AHardwareBuffer_release(dest);
    return ok && parked();
}

static camera_metadata_t *exposure(const camera_metadata_t *src) {
    static const uint32_t allowed[] = {
        ANDROID_SENSOR_TIMESTAMP, ANDROID_SENSOR_EXPOSURE_TIME, ANDROID_SENSOR_SENSITIVITY,
        ANDROID_SENSOR_FRAME_DURATION, ANDROID_REQUEST_PIPELINE_DEPTH, ANDROID_CONTROL_AE_STATE,
        ANDROID_SENSOR_TEST_PATTERN_MODE
    };
    if (!src) return NULL;
    camera_metadata_t *result = allocate_camera_metadata(N(allowed), 128);
    if (!result) return NULL;
    for (size_t i = 0; i < N(allowed); i++) {
        camera_metadata_ro_entry_t e;
        if (find_camera_metadata_ro_entry(src, allowed[i], &e)) continue;
        if (e.count != 1 || add_camera_metadata_entry(result, allowed[i], e.data.u8, 1)) {
            free_camera_metadata(result);
            return NULL;
        }
    }
    sort_camera_metadata(result);
    return result;
}

static void notify(const camera3_callback_ops_t *self, const camera3_notify_msg_t *msg) {
    (void)self;
    if (!client || !msg) return;
    camera3_notify_msg_t clean = {.type = msg->type};
    switch (msg->type) {
    case CAMERA3_MSG_SHUTTER:
        clean.message.shutter.frame_number = msg->message.shutter.frame_number;
        clean.message.shutter.timestamp = msg->message.shutter.timestamp;
        break;
    case CAMERA3_MSG_ERROR:
        clean.message.error.frame_number = msg->message.error.frame_number;
        clean.message.error.error_code = msg->message.error.error_code;
        if (msg->message.error.error_stream == output) clean.message.error.error_stream = output;
        break;
    default:
        return;
    }
    client->notify(client, &clean);
}

static void error(uint32_t frame, int code) {
    camera3_notify_msg_t msg = {.type = CAMERA3_MSG_ERROR};
    msg.message.error.frame_number = frame;
    msg.message.error.error_code = code;
    if (code == CAMERA3_MSG_ERROR_BUFFER) msg.message.error.error_stream = output;
    client->notify(client, &msg);
}

static void result(const camera3_callback_ops_t *self, const camera3_capture_result_t *r) {
    (void)self;
    if (!r || !client) return;
    Slot *s = NULL;
    pthread_mutex_lock(&queue_lock);
    for (size_t i = 0; i < N(slots); i++) {
        if (slots[i].busy && !slots[i].returning && slots[i].frame == r->frame_number) {
            s = &slots[i];
            s->returning = true;
            break;
        }
    }
    if (!s) failed = true;
    bool stop = failed;
    pthread_mutex_unlock(&queue_lock);
    if (!s) {
        error(r->frame_number, CAMERA3_MSG_ERROR_DEVICE);
        return;
    }
    camera3_stream_buffer_t out = s->destination;
    const camera3_stream_buffer_t *in = r->output_buffers;
    bool valid = r->num_output_buffers == 1 && in && in->stream == output &&
        in->buffer && *in->buffer == s->handle && !r->input_buffer;
    bool synced = valid && ready(in->release_fence);
    if (valid && in->release_fence >= 0) {
        if (synced) close(in->release_fence);
        else {
            s->quarantined = true;
            s->fence = in->release_fence;
        }
    }
    bool ok = synced && !stop && in->status == CAMERA3_BUFFER_STATUS_OK &&
              parked() && deliver(s);
    if (ok) {
        if (out.acquire_fence >= 0) close(out.acquire_fence);
        out.release_fence = -1;
    } else {
        out.release_fence = out.acquire_fence;
        out.status = CAMERA3_BUFFER_STATUS_ERROR;
        if (!valid || in->status == CAMERA3_BUFFER_STATUS_OK)
            error(r->frame_number, CAMERA3_MSG_ERROR_BUFFER);
    }
    out.acquire_fence = -1;
    camera_metadata_t *metadata = exposure(r->result);
    if (r->result && !metadata) error(r->frame_number, CAMERA3_MSG_ERROR_RESULT);
    camera3_capture_result_t scalar = {.frame_number = r->frame_number, .result = metadata,
        .num_output_buffers = 1, .output_buffers = &out, .partial_result = metadata ? 1 : 0};
    pthread_mutex_lock(&queue_lock);
    if (!synced || !parked()) failed = true;
    s->busy = s->returning = false;
    pthread_mutex_unlock(&queue_lock);
    client->process_capture_result(client, &scalar);
    if (metadata) free_camera_metadata(metadata);
}

static const camera3_callback_ops_t receiver = {.process_capture_result = result, .notify = notify};

static int initialize(const camera3_device_t *d, const camera3_callback_ops_t *cb) {
    if (d != &device || !sensor || client || !cb || !cb->process_capture_result ||
        !cb->notify || !parked()) return -EINVAL;
    client = cb;
    int rc = sensor->ops->initialize(sensor, &receiver);
    if (rc) client = NULL;
    return rc;
}

static const camera_metadata_t *settings(const camera3_device_t *d, int type) {
    return d == &device && sensor && type == CAMERA3_TEMPLATE_PREVIEW
        ? sensor->ops->construct_default_request_settings(sensor, type) : NULL;
}

static int flush(const camera3_device_t *d) {
    return d == &device && sensor ? sensor->ops->flush(sensor) : -ENODEV;
}

static void dump(const camera3_device_t *d, int fd) { (void)d; (void)fd; }

static camera3_device_ops_t ops = {
    .initialize = initialize, .configure_streams = configure,
    .construct_default_request_settings = settings, .process_capture_request = request,
    .dump = dump, .flush = flush
};

static int finish(hw_device_t *d) {
    pthread_mutex_lock(&module_lock);
    if (d != &device.common || !sensor) {
        pthread_mutex_unlock(&module_lock);
        return -EINVAL;
    }
    if (client) sensor->ops->flush(sensor);
    int rc = sensor->common.close(&sensor->common);
    clear_pool();
    client = NULL;
    sensor = NULL;
    pthread_mutex_unlock(&module_lock);
    return rc;
}

static int start(const hw_module_t *m, const char *id, hw_device_t **out) {
    if (!id || strcmp(id, "0") || !out || !m || count() != 1 || !parked()) return -EINVAL;
    pthread_mutex_lock(&module_lock);
    int rc = -EBUSY;
    if (sensor || !clear_pool()) goto done;
    hw_device_t *raw = NULL;
    rc = backend->common.methods->open(&backend->common, id, &raw);
    if (rc) goto done;
    camera3_device_t *next = (camera3_device_t *)raw;
    if (!raw || raw->tag != HARDWARE_DEVICE_TAG || raw->version != CAMERA_DEVICE_API_VERSION_3_3 ||
        !raw->close || !next->ops || !next->ops->initialize || !next->ops->configure_streams ||
        !next->ops->process_capture_request || !next->ops->construct_default_request_settings ||
        !next->ops->flush || !parked()) {
        if (raw && raw->close) raw->close(raw);
        rc = -ENODEV;
        goto done;
    }
    sensor = next;
    failed = false;
    device = (camera3_device_t){.common = {.tag = HARDWARE_DEVICE_TAG,
        .version = CAMERA_DEVICE_API_VERSION_3_3, .module = (hw_module_t *)m,
        .close = finish}, .ops = &ops};
    *out = &device.common;
done:
    pthread_mutex_unlock(&module_lock);
    return rc;
}

static int legacy(const hw_module_t *m, const char *id, uint32_t api, hw_device_t **out) {
    (void)m; (void)id; (void)api; (void)out;
    return -ENOSYS;
}
static int torch(const char *id, bool on) { (void)id; (void)on; return -ENOSYS; }
static hw_module_methods_t methods = {.open = start};
_Static_assert(sizeof(camera_module_t) == 344, "unexpected camera ABI");
__attribute__((visibility("default"))) camera_module_t HAL_MODULE_INFO_SYM = {
    .common = {
        .tag = HARDWARE_MODULE_TAG, .module_api_version = CAMERA_MODULE_API_VERSION_2_4,
        .hal_api_version = HARDWARE_HAL_API_VERSION, .id = CAMERA_HARDWARE_MODULE_ID,
        .name = "Primer Light Meter (scalar only)", .author = "PrimerOS", .methods = &methods
    },
    .get_number_of_cameras = count, .get_camera_info = info, .set_callbacks = callbacks,
    .open_legacy = legacy, .set_torch_mode = torch, .init = init
};
