package br.com.jh.bridge;

import android.app.*;
import android.app.job.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.Manifest;
import android.os.Build;

public final class Reminder extends JobService {
    static void schedule(Context c,boolean pending){
        JobScheduler scheduler=c.getSystemService(JobScheduler.class);
        scheduler.cancel(41);
        if(!pending || Build.VERSION.SDK_INT>=33 && c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                !=PackageManager.PERMISSION_GRANTED)return;
        scheduler.schedule(new JobInfo.Builder(41,new ComponentName(c,Reminder.class))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setMinimumLatency(900000).build());
    }
    public boolean onStartJob(JobParameters p){
        NotificationManager nm=getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel("bridge","Lembretes privados",NotificationManager.IMPORTANCE_LOW));
        Intent open=new Intent(this,Main.class);
        PendingIntent pi=PendingIntent.getActivity(this,0,open,PendingIntent.FLAG_IMMUTABLE);
        nm.notify(41,new Notification.Builder(this,"bridge").setSmallIcon(android.R.drawable.stat_notify_sync)
            .setVisibility(Notification.VISIBILITY_SECRET).setContentTitle("JH Bridge")
            .setContentText("Abra o aplicativo para conferir a sincronização.").setContentIntent(pi)
            .setAutoCancel(true).build());
        return false;
    }
    public boolean onStopJob(JobParameters p){return false;}
}
