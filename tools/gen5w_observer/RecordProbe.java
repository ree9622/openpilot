import java.io.*;
import java.util.*;

/** One foreground launch, numeric observations only. No network or vehicle API. */
public final class RecordProbe {
  public static void main(String[] args)throws Exception {
    NavProbe.clock.setTimeZone(TimeZone.getTimeZone("GMT+09:00"));
    File root=new File(args[0]);
    int duration=Integer.parseInt(args[1]);
    if(duration<1||duration>1800||!root.isDirectory())throw new IOException();
    if(root.getUsableSpace()<8000000L)throw new IOException();
    File path=new File(root,"K5-nav-"+System.currentTimeMillis()+".txt");
    if(!path.createNewFile())throw new IOException();
    final Process child=new ProcessBuilder("/system/bin/logcat","-b","main","-b","system","-v","time",
        "ClusterService:V","NavigationCluster:V","HMG-API:V","*:S").start();
    capture(path,child,duration);
  }

  static void capture(File path,final Process child,final int duration)throws Exception {
    final Timer timer=new Timer(true);
    final long start=System.nanoTime();
    final java.util.concurrent.atomic.AtomicBoolean expired=new java.util.concurrent.atomic.AtomicBoolean();
    int size=0,count=0;
    long second=-1;
    try(final PrintWriter w=new PrintWriter(new OutputStreamWriter(new FileOutputStream(path),"US-ASCII"));
        BufferedReader r=new BufferedReader(new InputStreamReader(child.getInputStream(),"UTF-8"))){
      w.println("elapsed_ms kind raw_fields");
      w.println("0 start version=2");
      w.flush();
      timer.schedule(new TimerTask(){public void run(){
        expired.set(true);child.destroy();
      }},duration*1000L);
      timer.schedule(new TimerTask(){public void run(){
        synchronized(w){
          if(expired.get())return;
          w.println((System.nanoTime()-start)/1000000L+" heartbeat active=1");
          if(w.checkError())child.destroy();
        }
      }},10000L,10000L);
      String line;
      try{
        while(size<3980000 && (line=r.readLine())!=null){
          long now=System.currentTimeMillis();
          String value=NavProbe.sample(line,now);
          if(value==null)continue;
          synchronized(w){
            long elapsed=(System.nanoTime()-start)/1000000L;
            if(elapsed>=duration*1000L || expired.get())break;
            if(second!=elapsed/1000){second=elapsed/1000;count=0;}
            if(count>=25)continue;
            String row=elapsed+" "+value;
            w.println(row);if(w.checkError())break;
            size+=row.length()+1;count++;
          }
        }
      }catch(IOException e){if(!expired.get())throw e;}
      synchronized(w){
        long elapsed=(System.nanoTime()-start)/1000000L;
        int reason=expired.get() || elapsed>=duration*1000L ? 1 : size>=3980000 ? 2 : 3;
        expired.set(true);
        w.println(elapsed+" stop reason="+reason);
      }
    }finally{timer.cancel();child.destroy();}
  }
}
