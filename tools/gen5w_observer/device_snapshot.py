from pathlib import Path
import json, re, hashlib, shutil, os, subprocess, sys
EXTRA=('prebuilt','rednose/helpers/ekf_sym_pyx.cpp','selfdrive/modeld/models/supercombo.thneed','selfdrive/modeld/models/supercombo_badweights.thneed')
KEYS="""AvoidLKASFaultBeyond AvoidLKASFaultEnabled AvoidLKASFaultMaxAngle AvoidLKASFaultMaxFrame CameraOffsetAdj CurvDecelOption LaneWidth LanelessMode LateralControlMethod LiveSteerRatioPercent MaxSteer MultipleLateralUse OPKRNaviSelect OpkrLiveSteerRatio OpkrMaxAngleLimit OpkrMaxSteeringAngle OpkrSteerAngleCorrection OpkrSteerMethod OpkrTurnSteeringDisable OpkrVariableSteerDelta OpkrVariableSteerMax PathOffsetAdj SpeedLimitDecelOff SteerActuatorDelayAdj SteerDeltaDownAdj SteerDeltaUpAdj SteerRatioAdj SteerRatioMaxAdj SteerLimitTimerAdj TireStiffnessFactorAdj TorqueUseAngle TorqueKp TorqueKi TorqueKf TorqueFriction TorqueMaxLatAccel TorqueLiveLearning TorqueJerkGain OpkrSpeedLimitOffset OpkrSpeedLimitOffsetOption CalibrationParams LiveParameters""".split()
def digest(f):
    h=hashlib.sha256()
    with f.open("rb") as x:
        for b in iter(lambda:x.read(1048576),b""):h.update(b)
    return h.hexdigest()
def off(params):
    if (params/'IsOnroad').read_bytes().strip()!=b'0' or (params/'IsOffroad').read_bytes().strip()!=b'1':
        raise RuntimeError('offroad state required')
def copy_checked(src,dst):
    if src.is_symlink() or not src.is_file():raise ValueError('invalid file')
    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b)
    shutil.copymode(src,dst)
    if digest(src)!=digest(dst):raise ValueError('changed during copy')
    return digest(dst)
def snapshot(base,dest):
    params=base/'params/d'
    off(params)
    src=base/'openpilot'
    def git(*a):return subprocess.check_output(['git','-C',str(src),*a]).decode().strip()
    rev=git('rev-parse','HEAD')
    if rev!='490b50f5243de60dad0399b59643b0b2cd75eb87' or git('status','--porcelain','--untracked-files=no'):
        raise RuntimeError('baseline mismatch or modified tracked files')
    files=git('ls-files','--others','--exclude-standard').splitlines()
    if set(files)-set(EXTRA):raise RuntimeError('additional files need review')
    sources=[params/k for k in KEYS]+[src/k for k in EXTRA]
    if shutil.disk_usage(base).free<2*sum(f.stat().st_size for f in sources if f.is_file())+512*1024**2:
        raise RuntimeError("not enough free space for verified backup")
    if not (params/'LateralControlMethod').is_file():
        raise RuntimeError("steering setting missing")
    dest.mkdir(mode=0o700,exist_ok=False)
    checks={}
    for path,root,name in [(params/k,'params',k) for k in KEYS]+[(src/k,'extras',k) for k in EXTRA]:
        if path.exists():
            off(params)
            key=root+'/'+name
            checks[key]=copy_checked(path,dest/key)
    off(params)
    if git('rev-parse','HEAD')!=rev or git('status','--porcelain','--untracked-files=no'):raise RuntimeError('source changed')
    (dest/'verified.json').write_text(json.dumps(dict(revision=rev,files=checks),indent=2))
def recover(snapshot,dest):
    meta=json.loads((snapshot/'verified.json').read_text())
    allowed={'extras/'+n for n in EXTRA}|{'params/'+n for n in KEYS}
    if not set(meta['files']).issubset(allowed):raise ValueError('unexpected file')
    for name,h in meta['files'].items():
        if digest(snapshot/name)!=h:raise ValueError('backup mismatch')
    dest.mkdir(mode=0o700,exist_ok=False)
    for name,h in meta['files'].items():
        if copy_checked(snapshot/name,dest/name)!=h:raise ValueError('restore mismatch')


def verify_original(base,dest):
    off(base/'params/d')
    meta=json.loads((dest/'verified.json').read_text())
    if subprocess.check_output(['git','-C',str(base/'openpilot'),'rev-parse','HEAD']).decode().strip()!=meta['revision']:
        raise RuntimeError('version changed')
    for prefix,root,names in [('params',base/'params/d',KEYS),('extras',base/'openpilot',EXTRA)]:
        for name in names:
            f=root/name
            expected=meta['files'].get(prefix+'/'+name)
            if f.is_symlink() or (digest(f) if f.exists() else None)!=expected:
                raise RuntimeError("original changed")
    return len(meta['files'])


if __name__=="__main__":
    os.umask(0o077)
    token=sys.argv[1]
    if not re.fullmatch("[a-f0-9]{32}",token):
        raise ValueError("invalid run")
    base=Path("/data")
    dst=base/("c2-backup-"+token)
    if sys.argv[2]=="backup":
        snapshot(base,dst)
        recover(dst,base/("c2-preview-"+token))
    print("verified",verify_original(base,dst))
