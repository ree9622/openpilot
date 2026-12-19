import java.io.*;
import java.util.*;

/** Read the published v1 road snapshot only. No query trigger, writes to Settings or network. */
public final class RoadProbe {
  static final String KEY = "hmgapi_stock_road_graph_probe_v1";
  static final String HEADER = "elapsed_ms,status,age_ms,parcel,link,direction,overpass,underpass,edge_count,edges";
  private static String status(long t, String code) {
    return t + "," + code + ",,,,,,,,";
  }
  private static long number(String s) {
    if (!s.matches("[0-9]{1,19}")) throw new NumberFormatException();
    return Long.parseLong(s);
  }
  static String parse(String raw, long now, long start) {
    if (raw == null || raw.equals("null") || raw.length() == 0) return status(now-start, "absent");
    if (raw.length() > 2400) return status(now-start, "invalid");
    String[] a = raw.split(",", -1);
    try {
      if (a.length < 2) return status(now-start,"invalid");
      long at = number(a[0]);
      if (at > now || at < start || now-at > 2500) return status(now-start, "stale");
      if (!"0".equals(a[1])) return status(now-start,"source_error");
      if (a.length < 8) return status(now-start,"invalid");
      long n = number(a[7]);
      if (n > 32 || a.length != 8+2*n) return status(now-start,"invalid");
      StringBuilder row = new StringBuilder().append(now-start).append(",ok,").append(now-at);
      for (int i=2; i<=7; ++i) {
        long v = number(a[i]);
        if (i >= 4 && i <= 6 && v > 1) return status(now-start, "unsupported_flags");
        row.append(',').append(v);
      }
      row.append(',');
      for (int i=8; i<a.length; i+=2) {
        if (i>8) row.append('|');
        row.append(number(a[i])).append(':').append(number(a[i+1]));
      }
      return row.toString();
    } catch (NumberFormatException bad) {
      return status(now-start,"invalid");
    }
  }
  static long elapsed() throws Exception {
    return (Long)Class.forName("android.os.SystemClock").getMethod("elapsedRealtime").invoke(null);
  }
  static String read(final Timer timer) throws IOException {
    final Process p = new ProcessBuilder("/system/bin/settings","get","global",KEY).start();
    TimerTask deadline = new TimerTask() { public void run() { p.destroy(); } };
    timer.schedule(deadline, 1500);
    try {
      BufferedReader input = new BufferedReader(new InputStreamReader(p.getInputStream(), "UTF-8"));
      String line = input.readLine();
      if (p.waitFor() != 0) throw new IOException("settings");
      return line;
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
      throw new IOException("interrupted");
    } finally {
      deadline.cancel();
      p.destroy();
    }
  }
  public static void main(String[] args) throws Exception {
    if (args.length == 1 && args[0].equals("--fixtures")) {
      BufferedReader in = new BufferedReader(new InputStreamReader(System.in,"UTF-8"));
      String line;
      while ((line=in.readLine())!=null) System.out.println(parse(line,10000,5000));
      return;
    }
    if (args.length != 1 || !args[0].matches("/storage/usb[01]")) return;
    File root = new File(args[0]);
    File marker = new File(root, "ROAD-started.txt");
    File output = new File(root, "road.csv");
    if (!marker.isFile() || !output.createNewFile()) return;
    long start = elapsed();
    Timer timer = new Timer(true);
    try (PrintWriter out = new PrintWriter(new OutputStreamWriter(new FileOutputStream(output),"UTF-8"))) {
      out.println(HEADER);
      while (marker.isFile() && elapsed()-start < 120000) {
        try {
          String raw = read(timer);
          out.println(parse(raw,elapsed(),start));
        } catch (IOException e) {
          out.println(status(elapsed()-start,"read_error"));
        }
        if (out.checkError()) break;
        Thread.sleep(2000);
      }
    } finally { timer.cancel(); }
  }
}
