package io.c2nav.observer;

import android.app.Activity;
import android.os.Bundle;
import android.widget.*;
import android.view.*;
import java.io.*;
import java.net.*;
import java.security.MessageDigest;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** Manual observation stops on pause. Paired sessions have a fixed deadline. */
public class Main extends Activity {
  public static final class Paired extends Main {}
  private TextView status;
  private Button button;
  private boolean paired;
  private String pending;
  private long duration=1800000;
  private volatile Thread active;
  private volatile Process reader;
  private final android.os.Handler ui=new android.os.Handler();
  private final Runnable timeout=new Runnable(){public void run(){stop("진단 시간 종료");}};

  static final int BG=0xff0b1827, WHITE=0xfff4f8ff, ACCENT=0xff75e6d3;
  static void style(Button b,int color){
    b.setTextColor(WHITE);b.setBackgroundColor(color);b.setTextSize(18);
    b.setPadding(15,10,15,10);
    LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
    lp.setMargins(0,6,0,6);
    b.setLayoutParams(lp);
  }
  TextView line(LinearLayout panel,String text,int size){
    TextView t=new TextView(this);
    t.setTextColor(WHITE);t.setBackgroundColor(BG);t.setText(text);t.setTextSize(size);t.setPadding(6,8,6,8);panel.addView(t);
    return t;
  }

  public void onCreate(Bundle bundle){
    super.onCreate(bundle);
    ScrollView scroll=new ScrollView(this);
    LinearLayout panel=new LinearLayout(this);
    panel.setOrientation(LinearLayout.VERTICAL);
    panel.setPadding(28,15,28,15);
    scroll.setBackgroundColor(BG);panel.setBackgroundColor(BG);scroll.addView(panel);
    line(panel,"콤마 내비 연결    /    정차 진단   1.7",26);
    line(panel,this instanceof Paired ?
      "연동 진단  ·  화면을 바꿔도 지정 시간까지 진행합니다.\n종료 버튼 또는 뒤로 가기로 중지하세요." :
      "등록 후 같은 무선망에서 아래 직접 연결을 누르세요.\n수동 연결만 화면을 벗어나면 종료됩니다.",17);
    Button wifi=new Button(this);
    style(wifi,0xff14568b);
    wifi.setText("와이파이 검색  ·  핫스팟 직접 연결");
    wifi.setOnClickListener(new View.OnClickListener(){public void onClick(View v){
      startActivity(new android.content.Intent(Main.this,Wifi.class));
    }});
    panel.addView(wifi);
    getExternalFilesDir(null);
    status=line(panel,"대기 중",19);
    status.setTextColor(ACCENT);
    button=new Button(this);style(button,0xff146459);
    button.setText("연결 확인 및 관측 시작");
    panel.addView(button);
    button.setOnClickListener(new View.OnClickListener(){public void onClick(View v){
      if(active!=null){stop("사용자 종료");return;}
      final String session=pending;
      pending=null;
      button.setText("종료");
      status.setText("수신기 확인 중");
      active=new Thread(new Runnable(){public void run(){observe(session);}});
      ui.postDelayed(timeout,duration);
      active.start();
    }});
    Button direct=new Button(this);style(direct,0xff04765a);
    direct.setText("등록된 콤마와 직접 연결  ·  화면 전환 후에도 15분 기록");
    direct.setOnClickListener(new View.OnClickListener(){public void onClick(View v){
      if(active!=null)return;
      pending="direct";paired=true;duration=900000;
      button.performClick();
    }});
    panel.addView(direct);
    if(new File(getFilesDir(),"direct.txt").isFile()){
      panel.removeView(direct);
      panel.addView(direct,panel.indexOfChild(button));
    }
    setContentView(scroll);
    String id=getIntent().getStringExtra("c2session");
    if(this instanceof Paired && bundle==null && id!=null && id.matches("[a-f0-9]{32}")){
      pending=id;
      paired=true;
      duration=1000L*Math.min(1800,Math.max(1,getIntent().getIntExtra("seconds",900)));
      button.performClick();
    }
  }

  protected void onPause(){if(!paired || isFinishing())stop("대기 중");super.onPause();}
  protected void onDestroy(){stop("종료");super.onDestroy();}

  synchronized void stop(String text){
    ui.removeCallbacks(timeout);
    paired=false;
    Thread previous=active;
    active=null;
    if(previous!=null)previous.interrupt();
    if(reader!=null){reader.destroy();reader=null;}
    status.setText(text);
    button.setText("연결 확인 및 관측 시작");
  }

  void show(final String message,final boolean done){
    final Thread owner=Thread.currentThread();
    ui.post(new Runnable(){public void run(){
      if(active!=owner)return;
      if(done)stop(message);else status.setText(message);
    }});
  }

  void handshake(DatagramSocket sock,Mac mac) throws Exception {
    byte[] hello=NavProbe.sign(mac,"obs1 "+System.currentTimeMillis()+" 1 ready");
    sock.send(new DatagramPacket(hello,hello.length));
    byte[] data=new byte[33];
    DatagramPacket reply=new DatagramPacket(data,33);
    sock.receive(reply);
    if(reply.getLength()!=32)throw new IOException();
    byte[] received=new byte[32];
    System.arraycopy(data,0,received,0,32);
    mac.update("ack ".getBytes("US-ASCII"));
    if(!MessageDigest.isEqual(mac.doFinal(hello),received))throw new IOException();
  }

  static String hex(byte[] bytes){
    StringBuilder out=new StringBuilder();
    for(byte b:bytes)out.append(String.format(java.util.Locale.US,"%02x",b&255));
    return out.toString();
  }

  static String discover(DatagramSocket socket, Mac mac, String host) throws Exception {
    return discover(socket,mac,host,"find ");
  }

  static String discover(DatagramSocket socket, Mac mac, String host, String prefix) throws Exception {
    byte[] nonce=new byte[16];
    new java.security.SecureRandom().nextBytes(nonce);
    String n=hex(nonce);
    byte[] request=NavProbe.sign(mac,prefix+n);
    socket.setBroadcast(true);
    socket.setSoTimeout(1300);
    for(int i=0;i<4;i++){
      InetAddress dest=InetAddress.getByName(i==0?host:"255.255.255.255");
      socket.send(new DatagramPacket(request,request.length,dest,39743));
      DatagramPacket reply=new DatagramPacket(new byte[104],104);
      try{socket.receive(reply);}catch(SocketTimeoutException ignored){continue;}
      if(reply.getLength()!=103 || reply.getPort()!=39743)continue;
      String body=new String(reply.getData(),0,71,"US-ASCII");
      if(!body.startsWith("offer "+n+" ") ||
         !MessageDigest.isEqual(NavProbe.sign(mac,body),java.util.Arrays.copyOf(reply.getData(),103)))continue;
      socket.connect(reply.getAddress(),39743);
      return hex(mac.doFinal(("session "+body).getBytes("US-ASCII")));
    }
    throw new IOException();
  }

  interface Feed {
    boolean running();
    String next() throws IOException;
    void status(String text);
  }

  static void pulse(DatagramSocket sock,Mac mac) throws Exception {
    byte[] packet=NavProbe.sign(mac,"ping "+System.currentTimeMillis());
    sock.send(new DatagramPacket(packet,packet.length));
    DatagramPacket reply=new DatagramPacket(new byte[33],33);
    sock.receive(reply);
    mac.update("ack ".getBytes("US-ASCII"));
    if(reply.getLength()!=32 || !MessageDigest.isEqual(mac.doFinal(packet),
          java.util.Arrays.copyOf(reply.getData(),32)))throw new IOException();
  }

  void maintain(String host,String key,Feed feed) throws Exception {
    int retries=0, sessions=0;
    while(feed.running()){
      try(DatagramSocket socket=new DatagramSocket()){
        Mac mac=Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key.getBytes("US-ASCII"),"HmacSHA256"));
        String sk=discover(socket,mac,host,"seek ");
        if(!feed.running())return;
        mac.init(new SecretKeySpec(sk.getBytes("US-ASCII"),"HmacSHA256"));
        socket.setSoTimeout(1500);
        try{
          for(int i=0;feed.running();i++){
            try{handshake(socket,mac);break;}
            catch(SocketTimeoutException e){if(i>=2)throw e;}
          }
          if(!feed.running())return;
          sessions++;
          feed.status(sessions==1?"직접 연결 확인":"재접속 확인 · 새 기록 시작");
          int misses=0,count=0;
          long seq=1, second=0, nextPulse=System.nanoTime()+10000000000L;
          while(feed.running()){
            if(System.nanoTime()-nextPulse>=0){
              nextPulse=System.nanoTime()+10000000000L;
              try{
                pulse(socket,mac);
                if(misses>0)feed.status("수신 재개");
                misses=0;retries=0;
              }catch(IOException e){
                if(++misses>=3)throw e;
                feed.status("응답 대기 중");
              }
            }
            String line=feed.next();
            if(line==null){Thread.sleep(50);continue;}
            long now=System.currentTimeMillis();
            if(second!=now/1000){second=now/1000;count=0;}
            if(misses>0 || count>=25)continue;
            String data=NavProbe.sample(line,now);
            if(data==null || !feed.running())continue;
            byte[] b=NavProbe.sign(mac,"obs1 "+now+" "+(++seq)+" "+data);
            socket.send(new DatagramPacket(b,b.length));count++;
            feed.status("연결 중 · 안내 송신 "+(seq-1)+"건");
          }
        }finally{
          try{
            byte[] b=NavProbe.sign(mac,"end");
            socket.send(new DatagramPacket(b,b.length));
          }catch(IOException ignored){}
        }
      }catch(EOFException e){throw e;}
       catch(IOException e){
        if(!feed.running())return;
        retries=Math.min(4,retries+1);
        feed.status("자동 재접속 중 · 수신기 1.7과 무선망 확인");
        for(int j=0;j<(10<<retries) && feed.running();j++)Thread.sleep(100);
      }
    }
  }

  void observe(String session){
    DatagramSocket sock=null;
    boolean saved="direct".equals(session);
    boolean register=session!=null && !saved && getIntent().getBooleanExtra("register",false);
    boolean direct=saved||register;
    java.util.Timer timer=null;
    byte[] end=null;
    String sessionKey=null;
    Process child=null;
    try {
      File root=getExternalFilesDir(null);
      if(root==null){show("앱 저장 공간 없음",true);return;}
      File pair=saved?new File(getFilesDir(),"direct.txt"):new File(root,session==null?"nav-pair.txt":"once-"+session+".txt");
      if(!pair.isFile()||pair.length()>100){show(saved?"먼저 노트북에서 기기를 등록하세요":"연결 파일 없음  ·  수신기 설정이 필요합니다",true);return;}
      String host,key;
      try(BufferedReader br=new BufferedReader(new FileReader(pair))){
        host=br.readLine();key=br.readLine();
      }
      if(session!=null && !saved && (Math.abs(System.currentTimeMillis()-pair.lastModified())>120000 || !pair.delete())){
        show("일회 연결 파일 만료 또는 정리 실패",true);return;
      }
      if(host==null||key==null||!key.matches("[0-9a-f]{64}")||
          !host.matches("(10\\.|192\\.168\\.|172\\.(1[6-9]|2[0-9]|3[01])\\.)[0-9.]+")||
          !host.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}"))throw new IOException();
      for(String part:host.split("\\."))if(Integer.parseInt(part)>255)throw new IOException();
      if(saved){
        synchronized(this){
          if(active!=Thread.currentThread())return;
          reader=child=new ProcessBuilder("/system/bin/logcat","-v","time","-b","main","-b","system",
            "ClusterService:V","HMG-API:V","*:S").redirectErrorStream(true).start();
        }
        final Process logs=child;
        final BufferedReader input=new BufferedReader(new InputStreamReader(child.getInputStream(),"UTF-8"));
        maintain(host,key,new Feed(){
          public boolean running(){return active==Thread.currentThread();}
          public void status(String text){show(text,false);}
          public String next() throws IOException {
            if(input.ready()){
              String s=input.readLine();
              if(s==null)throw new EOFException();
              return s;
            }
            try{logs.exitValue();throw new EOFException();}
            catch(IllegalThreadStateException alive){return null;}
          }
        });
        return;
      }
      Mac mac=Mac.getInstance("HmacSHA256");
      mac.init(new SecretKeySpec(key.getBytes("US-ASCII"),"HmacSHA256"));
      sock=new DatagramSocket();
      if(direct){
        sessionKey=discover(sock,mac,host);
        mac.init(new SecretKeySpec(sessionKey.getBytes("US-ASCII"),"HmacSHA256"));
      }else sock.connect(InetAddress.getByName(host),39742);
      sock.setSoTimeout(2000);
      long seq=1;
      if(active!=Thread.currentThread())return;
      for(int attempt=0;attempt<4;attempt++){
        if(active!=Thread.currentThread())return;
        try{handshake(sock,mac);break;}
        catch(SocketTimeoutException e){if(attempt==3)throw e;}
      }
      if(active!=Thread.currentThread())return;
      if(register){
        try(FileOutputStream f=openFileOutput("direct.txt",MODE_PRIVATE)){
          f.write((host+"\n"+key+"\n").getBytes("US-ASCII"));
        }
      }
      if(direct){
        end=NavProbe.sign(mac,"end");
        final DatagramSocket link=sock;
        final Mac pulse=Mac.getInstance("HmacSHA256");
        pulse.init(new SecretKeySpec(sessionKey.getBytes("US-ASCII"),"HmacSHA256"));
        timer=new java.util.Timer(true);
        timer.schedule(new java.util.TimerTask(){public void run(){
          try{
            byte[] b=NavProbe.sign(pulse,"ping "+System.currentTimeMillis());
            link.send(new DatagramPacket(b,b.length));
          }catch(Exception ignored){cancel();}
        }},10000,10000);
      }
      show("수신기 응답 확인  ·  순정 안내 미확인",false);
      synchronized(this){
        if(active!=Thread.currentThread())return;
        reader=child=new ProcessBuilder("/system/bin/logcat","-v","time","-b","main","-b","system",
                                      "ClusterService:V","HMG-API:V","*:S").redirectErrorStream(true).start();
      }
      BufferedReader in=new BufferedReader(new InputStreamReader(child.getInputStream(),"UTF-8"));
      long second=0;
      int count=0;
      String line;
      while(active==Thread.currentThread()&&(line=in.readLine())!=null){
        long now=System.currentTimeMillis();
        if(second!=now/1000){second=now/1000;count=0;}
        if(count>=25)continue;
        String data=NavProbe.sample(line,now);
        if(data==null)continue;
        count++;
        byte[] packet=NavProbe.sign(mac,"obs1 "+now+" "+(++seq)+" "+data);
        if(active!=Thread.currentThread())break;
        sock.send(new DatagramPacket(packet,packet.length));
        show("수신기 응답 확인  ·  순정 이벤트 송신 "+(seq-1)+"건",false);
      }
      show("안내 기록 읽기 종료  ·  접근 가능 여부 확인 필요",true);
    }catch(Exception e){
      show("연결 또는 읽기 실패  ·  수신기 재시작 후 주소와 시계를 확인하세요",true);
    }finally{
      if(timer!=null)timer.cancel();
      if(end!=null && sock!=null)try{sock.send(new DatagramPacket(end,end.length));}catch(Exception ignored){}
      if(sock!=null)sock.close();
      if(child!=null)child.destroy();
    }
  }
}
