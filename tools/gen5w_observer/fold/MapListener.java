package io.c2nav.fold;

import android.app.Notification;
import android.os.SystemClock;
import android.service.notification.*;

public final class MapListener extends NotificationListenerService {
  static volatile boolean connected;
  static volatile int received,nav,cameras,turns;
  static volatile long until,latest;
  static volatile String last="";
  static synchronized void begin(){
    received=nav=cameras=turns=0;last="";latest=0;
    until=SystemClock.elapsedRealtime()+1800000L;
  }
  public void onListenerConnected(){connected=true;}
  public void onListenerDisconnected(){connected=false;}
  public void onNotificationPosted(StatusBarNotification sb){
    if(sb==null||!"com.nhn.android.nmap".equals(sb.getPackageName()))return;
    synchronized(MapListener.class){
      if(SystemClock.elapsedRealtime()>=until)return;
      received++;
      Notification n=sb.getNotification();
      if(n==null||!Notification.CATEGORY_NAVIGATION.equals(n.category))return;
      nav++;
      try{
        Guide g=new Guide();
        if(n.extras!=null){
          for(String k:new String[]{Notification.EXTRA_TITLE,Notification.EXTRA_TEXT,Notification.EXTRA_BIG_TEXT,Notification.EXTRA_SUB_TEXT})
            g.accept(n.extras.getCharSequence(k));
          CharSequence[] lines=n.extras.getCharSequenceArray(Notification.EXTRA_TEXT_LINES);
          if(lines!=null)for(int i=0;i<Math.min(lines.length,12);i++)g.accept(lines[i]);
        }
        if(g.camera)cameras++;
        if(g.turn)turns++;
        last=g.label();latest=SystemClock.elapsedRealtime();
      }catch(RuntimeException ignored){last="문구 형식 미지원";latest=SystemClock.elapsedRealtime();}
    }
  }
  @Override protected void dump(java.io.FileDescriptor fd, java.io.PrintWriter pw, String[] args){
    pw.println("fold-guide connected="+connected+" watching="+(SystemClock.elapsedRealtime()<until)
        +" map="+received+" nav="+nav+" turns="+turns+" cameras="+cameras);
  }
}
