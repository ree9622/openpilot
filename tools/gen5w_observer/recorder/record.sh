#!/system/bin/sh
umask 077
app=/data/nemesis/apps/c2nav.record
read boot < /proc/sys/kernel/random/boot_id || exit 1
case "$boot" in ''|*[!a-f0-9-]*) exit 1;; esac
for root in /storage/usb0 /storage/usb1; do
  [ -f "$root/K5Record/enable.txt" ] && [ ! -L "$root/K5Record" ] || continue
  [ -w "$root/K5Record" ] || { log -t K5Recorder no_write; exit 1; }
  work=$app/runtime-$boot
  msg=$(/system/bin/mkdir "$work" 2>&1) || { log -t K5Recorder "mkdir failure: ${msg##*:}"; exit 1; }
  /system/bin/mkdir "$work/dalvik-cache" || exit 1
  log -t K5Recorder starting
  trap "" HUP
  ( export ANDROID_DATA="$work"
  /system/bin/busybox setsid /system/bin/dalvikvm -cp "$app/NavProbe.jar" RecordProbe "$root/K5Record" 1800
  log -t K5Recorder "finished code=$?"
  rm -f "$work"/dalvik-cache/*
  rmdir "$work/dalvik-cache" "$work" ) </dev/null >/dev/null 2>&1 &
  exit 0
done
log -t K5Recorder no_marker
exit 1
