import java.io.*;
import java.net.*;
import java.util.*;
import java.util.regex.*;
import java.text.SimpleDateFormat;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** One-way diagnostic sample stream. No vehicle bus, Android settings or control APIs. */
public final class NavProbe {
  static final Pattern LOG = Pattern.compile(
    "^(\\d\\d-\\d\\d \\d\\d:\\d\\d:\\d\\d\\.\\d{3}) [VDIWEF]/(ClusterService|NavigationCluster|HMG-API) *\\( *\\d+\\): (.*)$");
  static final Pattern METHOD = Pattern.compile(
    "^NaviCluster\\.(updateNaviWarnDist\\w*|updateSLIFNaviInformation|updateISLWInformation|updateTBT\\w*|updateRemainDis)\\(\\)");
  static final Pattern FIELD = Pattern.compile(
    "(?i)\\b(speedLimit|limitSpeed|roadLimitSpeed|cameraSpeedLimit|warnDist|distance|remainDist|cameraDistance|trapType|cameraType|safetySign|barGraphLevel|turnType|direction|ev|dist)\\s*[:= ]\\s*(-?\\d{1,6})(?![\\w.])");
  // Raw codes only. Do not turn sentinel values into physical units or speed requests.
  static final Pattern SCC = Pattern.compile(
    "\\b(naviValidity|offRouteStatus|curLinkCntLane|curRoadClass|curLinkClass|nextCamType|nextCamDist|nextCamSpdLimit|rangeCamInfo|rangeCamDist|rangeCamSpdLimit|nextTurnDist1)\\s*[:=]\\s*(\\d{1,5})(?![\\w.])");
  static final Pattern AA_CODE = Pattern.compile(
    "\\b(side|angle|icon|display|bar|d)\\s+(-?\\d{1,6})(?![\\w.])");
  static final Pattern SUB = Pattern.compile(
    "^updateTBTSubInfo\\(\\)\\s+distance:\\s*(\\d{1,3})(?:\\.(\\d{1,3}))?\\s+unit:\\s*(\\d{1,2})(?:\\s|$)");
  static final SimpleDateFormat clock = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss.SSS", Locale.US);

  // Skip old logcat backlog before doing expensive date parsing on Dalvik.
  private static long cachedSecond=Long.MIN_VALUE;
  private static final String[] recent=new String[5];
  static boolean recentLine(String line,long now){
    long sec=now/1000;
    if(sec!=cachedSecond){
      for(int i=0;i<5;++i)recent[i]=clock.format(new Date((sec+1-i)*1000)).substring(5,19);
      cachedSecond=sec;
    }
    for(String t:recent)if(line.startsWith(t))return true;
    return false;
  }
  static String sample(String line, long now) throws Exception {
    if (line.length() > 4096 || !recentLine(line,now)) return null;
    Matcher log = LOG.matcher(line);
    if (!log.matches()) return null;
    clock.setLenient(false);
    long ts;
    try { ts = clock.parse(Calendar.getInstance(clock.getTimeZone()).get(Calendar.YEAR) + "-" + log.group(1)).getTime(); }
    catch (java.text.ParseException e) { return null; }
    if (ts > now + 250 || ts < now - 2500) return null;
    String msg = log.group(3), kind;
    if (log.group(2).equals("ClusterService")) {
      if (msg.startsWith("NaviCluster.updateSCC_HU_Navi_P()")) {
        Matcher f = SCC.matcher(msg);
        Map<String,String> codes = new LinkedHashMap<String,String>();
        while (f.find()) if (codes.put(f.group(1).toLowerCase(Locale.US),f.group(2))!=null) return null;
        String valid=codes.get("navivalidity");
        if (valid==null) return null;
        if (!"1".equals(valid)) return "scc_invalid navivalidity="+valid;
        StringBuilder record=new StringBuilder("scc_raw");
        for(Map.Entry<String,String> item:codes.entrySet())
          record.append(" ").append(item.getKey()).append("=").append(item.getValue());
        return record.toString();
      }
      Matcher m = METHOD.matcher(msg);
      if (!m.find()) return null;
      String method = m.group(1);
      kind = method.startsWith("updateNaviWarnDist") ? "warning" :
             method.startsWith("updateTBT") || method.equals("updateRemainDis") ? "turn" : "sign";
      msg = msg.substring(m.end());
    } else if (log.group(2).equals("NavigationCluster")) {
      Matcher sub=SUB.matcher(msg);
      if(!sub.find())return null;
      String frac=(sub.group(2)==null?"":sub.group(2))+"000";
      int scaled=Integer.parseInt(sub.group(1))*1000+Integer.parseInt(frac.substring(0,3));
      return "cluster_turn display_milli="+scaled+" unit_code="+sub.group(3);
    } else {
      msg = msg.replaceFirst("^\\[[^\\]]{1,80}\\] ", "");
      if (msg.startsWith("AA: turn ev ")) kind = "aa";
      else if (msg.startsWith("CarPlay: maneuver ")) kind = "cp";
      else if (msg.startsWith("AA: rerouting")) return "reroute";
      else return null;
    }
    StringBuilder out = new StringBuilder(kind);
    Matcher fields = FIELD.matcher(msg);
    Set<String> seen = new HashSet<String>();
    while (fields.find() && seen.size() < 12) {
      String key = fields.group(1).toLowerCase(Locale.US);
      if (seen.add(key)) out.append(" ").append(key).append("=").append(fields.group(2));
    }
    if ("aa".equals(kind)) {
      Matcher raw=AA_CODE.matcher(msg);
      while(raw.find() && seen.size()<12){
        String name="aa_"+raw.group(1);
        if(seen.add(name))out.append(" ").append(name).append("=").append(raw.group(2));
      }
    }
    // A marker with no fields is evidence of a call, never an inferred speed or distance.
    return out.toString();
  }

  static byte[] sign(Mac mac, String body) throws Exception {
    byte[] data = body.getBytes("US-ASCII");
    byte[] packet = Arrays.copyOf(data, data.length + 32);
    System.arraycopy(mac.doFinal(data), 0, packet, data.length, 32);
    return packet;
  }

  public static void main(String[] args) throws Exception {
    final File config = new File(args[0]);
    BufferedReader f = new BufferedReader(new FileReader(config));
    String host = f.readLine(), secret = f.readLine();
    f.close();
    if (host == null || !host.matches("(10\\.|192\\.168\\.|172\\.(1[6-9]|2\\d|3[01])\\.|127\\.0\\.0\\.)[0-9.]+")
        || !host.matches("\\d{1,3}(\\.\\d{1,3}){3}") || secret == null || !secret.matches("[0-9a-f]{64}"))
      throw new IOException("invalid pairing file");
    for (String part : host.split("\\.")) if (Integer.parseInt(part) > 255) throw new IOException("invalid host");
    InetAddress dest = InetAddress.getByName(host);
    Mac mac = Mac.getInstance("HmacSHA256");
    mac.init(new SecretKeySpec(secret.getBytes("US-ASCII"), "HmacSHA256"));
    final boolean replay = args.length == 2 && args[1].equals("--stdin");
    final java.util.concurrent.atomic.AtomicBoolean stopping = new java.util.concurrent.atomic.AtomicBoolean();
    if (!replay) clock.setTimeZone(TimeZone.getTimeZone("GMT+09:00"));
    final Process child = replay ? null : new ProcessBuilder("/system/bin/logcat", "-b", "main", "-b", "system",
        "-v", "time", "ClusterService:V", "NavigationCluster:V", "HMG-API:V", "*:S").redirectErrorStream(true).start();
    final long start = System.nanoTime();
    Timer timer = new Timer(true);
    if (!replay) timer.schedule(new TimerTask() {
      public void run() {
        if (!config.isFile() || System.nanoTime() - start >= 1800000000000L) {
          stopping.set(true);
          child.destroy();
          cancel();
        }
      }
    }, 1000, 1000);
    DatagramSocket socket = new DatagramSocket();
    try {
      BufferedReader input = new BufferedReader(new InputStreamReader(replay ? System.in : child.getInputStream(), "UTF-8"));
      long seq = 0, second = 0;
      if (!replay) {
        // The head unit can start before Wi-Fi has a route. Never queue stale samples.
        for (int attempt = 0; attempt < 60 && !stopping.get(); attempt++) {
          byte[] hello = sign(mac, "obs1 " + System.currentTimeMillis() + " " + (++seq) + " ready");
          try {
            socket.send(new DatagramPacket(hello, hello.length, dest, 39742));
            break;
          } catch (IOException offline) {
            Thread.sleep(1000);
          }
        }
      }
      int count = 0;
      String line;
      while (!stopping.get() && (line = input.readLine()) != null) {
        long t = System.currentTimeMillis();
        if (second != t / 1000) { second = t / 1000; count = 0; }
        if (count >= 25) continue;
        String value = sample(line, t);
        if (value == null) continue;
        count++;
        byte[] packet = sign(mac, (replay ? "test" : "obs1") + " " + t + " " + (++seq) + " " + value);
        try {
          socket.send(new DatagramPacket(packet, packet.length, dest, 39742));
        } catch (IOException offline) {
          if (replay) throw offline;
          // Drop this event. A later update will have a new timestamp.
        }
      }
    } catch (IOException closed) {
      if (!stopping.get()) throw closed;
    } finally {
      timer.cancel();
      socket.close();
      if (child != null) child.destroy();
    }
  }
}
