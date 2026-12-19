package io.c2nav.fold;

import android.app.Notification;
import android.os.SystemClock;
import android.service.notification.*;

public final class MapListener extends NotificationListenerService {
  static volatile boolean connected;
  static volatile int received,nav,cameras,turns,texts,distances,limits,custom,errors,displays,changes,previous;
  static volatile long until,latest;
  static volatile String last="";
  static synchronized void begin(){
    received=nav=cameras=turns=texts=distances=limits=custom=errors=displays=changes=previous=0;last="";latest=0;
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
      if(n==null||!(Notification.CATEGORY_NAVIGATION.equals(n.category)||Guide.matches(n.category,n.getChannelId(),sb.getId())))return;
      nav++;
      try{
        Guide g=new Guide();
        if(n.extras!=null){
          for(String k:new String[]{Notification.EXTRA_TITLE,Notification.EXTRA_TEXT,Notification.EXTRA_BIG_TEXT,Notification.EXTRA_SUB_TEXT})
            g.accept(n.extras.getCharSequence(k));
          for(String key:new String[]{"android.ongoingActivityNoti.primaryInfo","android.ongoingActivityNoti.secondaryInfo",
              "android.ongoingActivityNoti.chipExpandedText","android.shortCriticalText"}){
            Object item=n.extras.get(key);
            if(item instanceof CharSequence)g.displayField((CharSequence)item);
          }
          CharSequence[] lines=n.extras.getCharSequenceArray(Notification.EXTRA_TEXT_LINES);
          if(lines!=null)for(int i=0;i<Math.min(lines.length,12);i++)g.accept(lines[i]);
        }
        if(g.display>0){
          displays++;
          if(previous>0&&previous!=g.display)changes++;
          previous=g.display;
        }
        if(g.hasText)texts++;
        if(g.meters>0 && !(g.camera&&g.turn))distances++;
        if(g.speed>0)limits++;
        if(n.contentView!=null||n.bigContentView!=null)custom++;
        if(g.camera)cameras++;
        if(g.turn)turns++;
        last=g.label();latest=SystemClock.elapsedRealtime();
      }catch(RuntimeException ignored){errors++;last="문구 형식 미지원";latest=SystemClock.elapsedRealtime();}
    }
  }
  @Override protected void dump(java.io.FileDescriptor fd, java.io.PrintWriter pw, String[] args){
    pw.println("fold-guide connected="+connected+" watching="+(SystemClock.elapsedRealtime()<until)
        +" map="+received+" nav="+nav+" turns="+turns+" cameras="+cameras
        +" texts="+texts+" distances="+distances+" limits="+limits+" custom="+custom+" errors="+errors+" displaySamples="+displays+" displayChanges="+changes);
  }
}
