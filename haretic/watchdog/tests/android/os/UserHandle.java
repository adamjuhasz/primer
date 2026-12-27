package android.os;
public class UserHandle {
    public static int getAppId(int uid) { return uid % 100000; }
}
