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
    Timer timer=new Timer(true);
    timer.schedule(new TimerTask(){public void run(){child.destroy();}},duration*1000L);
    long start=System.nanoTime(),second=-1;
    int size=0,count=0;
    try(PrintWriter w=new PrintWriter(new OutputStreamWriter(new FileOutputStream(path),"US-ASCII"));
        BufferedReader r=new BufferedReader(new InputStreamReader(child.getInputStream(),"UTF-8"))){
      w.println("elapsed_ms kind raw_fields");w.flush();
      String line;
      while(size<4000000 && (line=r.readLine())!=null){
        long elapsed=(System.nanoTime()-start)/1000000L;
        if(elapsed>=duration*1000L)break;
        if(second!=elapsed/1000){second=elapsed/1000;count=0;}
        if(count>=25)continue;
        String value=NavProbe.sample(line,System.currentTimeMillis());
        if(value==null)continue;
        String row=elapsed+" "+value;
        w.println(row);if(w.checkError())break;
        size+=row.length()+1;count++;
      }
    }finally{timer.cancel();child.destroy();}
  }
}
