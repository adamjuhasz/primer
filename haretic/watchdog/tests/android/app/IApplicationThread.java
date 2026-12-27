package android.app;
import android.os.RemoteCallback;
import android.os.RemoteException;
public interface IApplicationThread {
    void schedulePing(RemoteCallback callback) throws RemoteException;
}
