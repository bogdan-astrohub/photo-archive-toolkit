"""Read-only Android photo comparison and verified copy, using Python and ADB."""
import csv
import hashlib
import os
import posixpath
import queue
import re
import shlex
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

EXT = set('jpg jpeg jpe jfif png webp heic heif avif gif bmp tif tiff dng raw cr2 cr3 nef arw raf rw2 orf mp4 mov m4v 3gp 3g2 avi mkv webm mts m2ts mpg mpeg wmv'.split())
HASH = re.compile(r'^[0-9a-f]{64}$')
BASE = Path(__file__).resolve().parent

@dataclass
class Record:
    phone: str
    size: int = -1
    digest: str = ''
    status: str = ''
    match: str = ''

class Cancelled(Exception): pass

def check(cancel):
    if cancel.is_set(): raise Cancelled('Operation cancelled.')

def sha_file(path, cancel):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            check(cancel)
            b = f.read(1024 * 1024)
            if not b: break
            h.update(b)
    return h.hexdigest()

def run_adb(adb, args, cancel, timeout=3600, serial=None):
    check(cancel)
    cmd = [adb] + (['-s', serial] if serial else []) + args
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    started = time.monotonic()
    try:
        while True:
            try:
                out, err = p.communicate(timeout=0.25)
                return p.returncode, out, err
            except subprocess.TimeoutExpired:
                check(cancel)
                if time.monotonic() - started > timeout:
                    raise RuntimeError('ADB timed out. Check the USB connection.')
    except BaseException:
        p.kill()
        p.communicate()
        raise

def get_device(adb, cancel):
    rc, out, err = run_adb(adb, ['devices'], cancel, 30)
    if rc: raise RuntimeError(err.decode(errors='replace'))
    rows = [line.split() for line in out.decode(errors='replace').splitlines() if '\t' in line]
    active = [r[0] for r in rows if len(r) >= 2 and r[1] == 'device']
    if len(active) != 1 or len(rows) != 1:
        raise RuntimeError('Connect exactly one unlocked Android phone; enable USB debugging and accept the authorisation prompt. ADB output:\n' + out.decode(errors='replace'))
    return active[0]

def shell(adb, serial, command, cancel):
    return run_adb(adb, ['shell','-T',command], cancel, serial=serial)

def is_media(path):
    return path.rsplit('.',1)[-1].lower() in EXT if '.' in path else False

def list_phone(adb, serial, cancel, log):
    # /sdcard is a symlink; trailing slash traverses the actual shared storage.
    command = "find /sdcard/ \\( -path '/sdcard/Android/data' -o -path '/sdcard/Android/obb' -o -name '.*' \\) -prune -o -type f -print0"
    rc, out, err = shell(adb, serial, command, cancel)
    if rc or err.strip():
        log('WARNING: phone listing may be incomplete: ' + err.decode(errors='replace').strip()[:2000])
    if rc and not out: raise RuntimeError('Could not list accessible shared storage. Unlock phone and reconnect.')
    paths = []
    for raw in out.split(b'\0'):
        if not raw: continue
        try: path = posixpath.normpath(raw.decode('utf-8'))
        except UnicodeDecodeError:
            log('WARNING: skipped a phone filename with unsupported encoding.'); continue
        if path.startswith('/sdcard/') and is_media(path): paths.append(path)
    return sorted(set(paths))

def batches(paths):
    batch, length = [], 0
    for p in paths:
        n = len(shlex.quote(p).encode('utf-8')) + 1
        if batch and (len(batch) >= 32 or length+n > 7000):
            yield batch; batch, length = [], 0
        batch.append(p); length += n
    if batch: yield batch

def hash_phone(adb, serial, paths, cancel, log, progress):
    records = []
    for batch in batches(paths):
        check(cancel)
        arg = ' '.join(shlex.quote(p) for p in batch)
        cmd = ('for f in ' + arg + '; do '
               'if s=$(stat -c %s "$f") && h=$(sha256sum < "$f") && s2=$(stat -c %s "$f") && [ "$s" = "$s2" ]; then '
               'printf "%s %s\\n" "$s" "${h%% *}"; else printf "ERROR\\n"; fi; done')
        rc, out, err = shell(adb, serial, cmd, cancel)
        lines = out.decode('ascii', errors='replace').splitlines()
        if rc or len(lines) != len(batch):
            log('WARNING: incomplete phone hash batch; all its entries marked unreadable. ' + err.decode(errors='replace')[:300])
            lines = ['ERROR'] * len(batch)
        for path, line in zip(batch, lines):
            fields = line.split()
            if len(fields) == 2 and fields[0].isdigit() and HASH.fullmatch(fields[1]):
                records.append(Record(path,int(fields[0]),fields[1]))
            else:
                records.append(Record(path,status='UNREADABLE'))
                log('WARNING: could not hash ' + path)
        progress(len(records),len(paths),'Hashing phone files')
    return records

def classify(records, folders, cancel, log, progress):
    wanted = {r.size for r in records if r.digest}
    target_hashes = {r.digest for r in records if r.digest}
    found = {}
    candidates = []
    seen = set()
    def walk_error(err): log('WARNING: laptop folder skipped: ' + str(err))
    for folder in folders:
        if not Path(folder).is_dir():
            log('WARNING: laptop folder unavailable: ' + str(folder)); continue
        for root, dirs, names in os.walk(folder, onerror=walk_error, followlinks=False):
            check(cancel)
            # Avoid looping through junctions and symbolic directory links.
            dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root,d)) and not getattr(os.path,'isjunction',lambda p:False)(os.path.join(root,d))]
            for name in names:
                check(cancel)
                p = os.path.join(root,name)
                try:
                    st = os.stat(p)
                    if st.st_size in wanted and os.path.isfile(p):
                        key = os.path.normcase(os.path.abspath(p))
                        if key not in seen: seen.add(key); candidates.append((p,st.st_size,st.st_mtime_ns))
                except OSError as e: log('WARNING: laptop file skipped: ' + str(e))
            progress(0,0,'Finding same-size laptop candidates: ' + str(len(candidates)))
    for i,(p,size,mtime) in enumerate(candidates,1):
        check(cancel)
        try:
            h = sha_file(p,cancel)
            st = os.stat(p)
            if (st.st_size,st.st_mtime_ns) != (size,mtime): raise OSError('File changed during scan')
            if h in target_hashes: found.setdefault(h,p)
        except OSError as e: log('WARNING: laptop file skipped: ' + p + ': ' + str(e))
        progress(i,len(candidates),'Hashing laptop candidates')
    missing = {}
    for r in records:
        if not r.digest: continue
        if r.digest in found: r.status='ALREADY BACKED UP'; r.match=found[r.digest]
        elif r.digest in missing: r.status='DUPLICATE ON PHONE'; r.match=missing[r.digest]
        else: r.status='MISSING'; missing[r.digest]=r.phone
    return records

def safe_part(s):
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', s).rstrip(' .') or '_'
    if s.split('.')[0].upper() in {'CON','PRN','AUX','NUL','COM1','COM2','COM3','COM4','COM5','COM6','COM7','COM8','COM9','LPT1','LPT2','LPT3','LPT4','LPT5','LPT6','LPT7','LPT8','LPT9','CONIN$','CONOUT$'}: s='_'+s
    return s

def new_target(base, phone):
    parts = [safe_part(x) for x in phone.removeprefix('/sdcard/').split('/') if x not in ('','.','..')]
    p = base.joinpath(*parts)
    p.parent.mkdir(parents=True,exist_ok=True)
    candidate = p; i=1
    while candidate.exists():
        candidate=p.with_name(f'{p.stem}__{i}{p.suffix}'); i+=1
    return candidate

def save_report(path, records):
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f); w.writerow(['Phone path','Bytes','SHA-256','Status','Matching laptop or phone path'])
        for r in records: w.writerow([r.phone,r.size if r.size>=0 else '',r.digest,r.status,r.match])

def copy_missing(adb, serial, records, destination, cancel, log, progress):
    base=Path(tempfile.mkdtemp(prefix='PhoneBackup_',dir=destination))
    pending=[r for r in records if r.status=='MISSING']
    log('Copying verified missing files into ' + str(base))
    try:
        for i,r in enumerate(pending,1):
            check(cancel)
            temp=None
            try:
                target=new_target(base,r.phone)
                fd, name=tempfile.mkstemp(prefix='.partial_',dir=base); os.close(fd); temp=Path(name)
                rc,out,err=run_adb(adb,['pull','-a',r.phone,str(temp)],cancel,serial=serial)
                if rc: raise OSError(err.decode(errors='replace') or out.decode(errors='replace'))
                if temp.stat().st_size != r.size or sha_file(temp,cancel)!=r.digest:
                    raise OSError('Copied file differs from scanned original. Rescan the phone.')
                # Exclusive creation: never overwrite an existing destination, even if a race occurs.
                created=False
                try:
                    with open(target,'xb') as dst:
                        created=True
                        with open(temp,'rb') as src: shutil.copyfileobj(src,dst,1024*1024)
                    os.utime(target,ns=(temp.stat().st_atime_ns,temp.stat().st_mtime_ns))
                    if sha_file(target,cancel)!=r.digest: raise OSError('Final copy failed checksum verification')
                except BaseException:
                    if created: target.unlink(missing_ok=True)
                    raise
                r.status='COPIED'; r.match=str(target)
            except Cancelled: raise
            except (OSError,RuntimeError) as e: log('COPY FAILED: '+r.phone+': '+str(e))
            finally:
                if temp is not None: temp.unlink(missing_ok=True)
            progress(i,len(pending),'Copying missing files')
    finally:
        copied={r.digest:r.match for r in records if r.status=='COPIED'}
        for r in records:
            if r.status=='DUPLICATE ON PHONE' and r.digest in copied:
                r.status='BACKED UP BY COPY'; r.match=copied[r.digest]
        save_report(base/'comparison_report.csv',records)
    return base

class App:
    def __init__(self,root):
        self.root=root; root.title('Phone Photo Backup'); root.geometry('840x680'); root.minsize(720,550)
        self.events=queue.Queue(); self.cancel=threading.Event(); self.running=False; self.records=[]; self.serial=None
        default=BASE/'platform-tools'/'adb.exe'
        self.adb=tk.StringVar(value=str(default) if default.exists() else (shutil.which('adb') or ''))
        self.dest=tk.StringVar(); self.status=tk.StringVar(value='Connect your phone and add all existing backup folders.')
        outer=ttk.Frame(root,padding=15); outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='Phone Photo Backup',font=('Segoe UI',20,'bold')).pack(anchor='w')
        ttk.Label(outer,text='Compare exact file contents. Copy only missing photos and videos. Nothing is deleted.').pack(anchor='w',pady=(0,12))
        line=ttk.Frame(outer); line.pack(fill='x'); ttk.Label(line,text='ADB program').pack(side='left'); ttk.Entry(line,textvariable=self.adb).pack(side='left',fill='x',expand=True,padx=8); self.adb_btn=ttk.Button(line,text='Browse…',command=self.pick_adb); self.adb_btn.pack(side='right')
        ttk.Label(outer,text='Existing photo folders on laptop / external disk (include all relevant folders)').pack(anchor='w',pady=(12,3))
        line=ttk.Frame(outer); line.pack(fill='x'); self.folders=tk.Listbox(line,height=4,selectmode='extended'); self.folders.pack(side='left',fill='x',expand=True)
        side=ttk.Frame(line); side.pack(side='right',padx=(8,0)); self.add_btn=ttk.Button(side,text='Add folder…',command=self.add_folder); self.add_btn.pack(fill='x'); self.del_btn=ttk.Button(side,text='Remove',command=self.remove_folder); self.del_btn.pack(fill='x',pady=4)
        line=ttk.Frame(outer); line.pack(fill='x',pady=10); ttk.Label(line,text='New backup location').pack(side='left'); ttk.Entry(line,textvariable=self.dest).pack(side='left',fill='x',expand=True,padx=8); self.dest_btn=ttk.Button(line,text='Browse…',command=self.pick_dest); self.dest_btn.pack(side='right')
        line=ttk.Frame(outer); line.pack(fill='x',pady=4)
        self.scan_btn=ttk.Button(line,text='1. Scan and compare',command=self.scan); self.scan_btn.pack(side='left')
        self.report_btn=ttk.Button(line,text='Save full CSV report',command=self.report,state='disabled'); self.report_btn.pack(side='left',padx=6)
        self.copy_btn=ttk.Button(line,text='2. Copy missing files',command=self.copy,state='disabled'); self.copy_btn.pack(side='left')
        self.stop_btn=ttk.Button(line,text='Cancel',command=self.cancel.set,state='disabled'); self.stop_btn.pack(side='right')
        self.bar=ttk.Progressbar(outer,mode='determinate'); self.bar.pack(fill='x',pady=(8,3)); ttk.Label(outer,textvariable=self.status,wraplength=790).pack(anchor='w')
        self.summary=ttk.Label(outer,text='No scan yet.',font=('Segoe UI',11,'bold'),wraplength=790); self.summary.pack(anchor='w',pady=6)
        self.preview=ttk.Treeview(outer,columns=('status','phone','match'),show='headings',height=7)
        for col,title,width in [('status','Status',145),('phone','Phone file',315),('match','Existing match',300)]: self.preview.heading(col,text=title); self.preview.column(col,width=width)
        self.preview.pack(fill='both',expand=True)
        ttk.Label(outer,text='Preview shows up to 500 records. CSV contains all records. Warnings below:').pack(anchor='w',pady=(6,0))
        self.logbox=tk.Text(outer,height=5,wrap='word',state='disabled'); self.logbox.pack(fill='both',expand=True)
        root.after(100,self.poll); root.protocol('WM_DELETE_WINDOW',self.close)
    def pick_adb(self):
        p=filedialog.askopenfilename(title='Select adb.exe',filetypes=[('ADB program','adb.exe'),('All files','*')]);
        if p: self.adb.set(p)
    def add_folder(self):
        p=filedialog.askdirectory(title='Choose an existing backup folder')
        if p and p not in self.folders.get(0,'end'): self.folders.insert('end',p); self.invalidate()
    def remove_folder(self):
        for i in reversed(self.folders.curselection()): self.folders.delete(i)
        self.invalidate()
    def invalidate(self):
        self.records=[]; self.copy_btn.configure(state='disabled'); self.report_btn.configure(state='disabled'); self.summary.configure(text='Folders changed. Please scan again.'); self.preview.delete(*self.preview.get_children())
    def pick_dest(self):
        p=filedialog.askdirectory(title='Choose where to save missing photos');
        if p: self.dest.set(p)
    def log(self,s): self.events.put(('log',s))
    def progress(self,n,total,msg): self.events.put(('progress',(n,total,msg)))
    def launch(self,fn,kind):
        self.running=True; self.cancel.clear(); self.set_buttons(); self.bar.configure(value=0); self.status.set('Starting…')
        def worker():
            try: self.events.put(('done',(kind,fn(),None)))
            except Exception as e: self.events.put(('done',(kind,None,str(e))))
        threading.Thread(target=worker,daemon=True).start()
    def set_buttons(self):
        for b in (self.adb_btn,self.add_btn,self.del_btn,self.dest_btn,self.scan_btn): b.configure(state='disabled' if self.running else 'normal')
        self.stop_btn.configure(state='normal' if self.running else 'disabled')
        self.report_btn.configure(state='normal' if self.records and not self.running else 'disabled')
        self.copy_btn.configure(state='normal' if not self.running and any(r.status=='MISSING' for r in self.records) else 'disabled')
    def scan(self):
        adb=self.adb.get().strip(); folders=list(self.folders.get(0,'end'))
        if not adb or not Path(adb).is_file(): return messagebox.showerror('ADB needed','Select adb.exe from the extracted Google platform-tools folder.')
        if not folders: return messagebox.showerror('Folders needed','Add at least one existing photo backup folder.')
        self.invalidate()
        self.logbox.configure(state='normal'); self.logbox.delete('1.0','end'); self.logbox.configure(state='disabled')
        def job():
            serial=get_device(adb,self.cancel); self.log('Connected device: '+serial)
            paths=list_phone(adb,serial,self.cancel,self.log); self.log(f'Found {len(paths)} accessible photo/video paths.')
            records=hash_phone(adb,serial,paths,self.cancel,self.log,self.progress)
            classify(records,folders,self.cancel,self.log,self.progress)
            return (adb,serial,records)
        self.launch(job,'scan')
    def copy(self):
        dest=self.dest.get().strip()
        if not dest or not Path(dest).is_dir(): return messagebox.showerror('Destination needed','Choose an existing destination folder.')
        missing=[r for r in self.records if r.status=='MISSING']; size=sum(r.size for r in missing)
        free=shutil.disk_usage(dest).free
        # At most one extra temporary file is needed for exclusive verified publication.
        if free < size+max((r.size for r in missing),default=0): return messagebox.showerror('Not enough space','Choose a disk with more free space.')
        if not messagebox.askyesno('Copy files?',f'Copy {len(missing):,} unique files ({size/1e9:.2f} GB) into a new folder? Nothing will be deleted or overwritten.'): return
        def job():
            if get_device(self.scanned_adb,self.cancel)!=self.serial: raise RuntimeError('Different phone connected. Scan again.')
            return copy_missing(self.scanned_adb,self.serial,self.records,dest,self.cancel,self.log,self.progress)
        self.launch(job,'copy')
    def report(self):
        p=filedialog.asksaveasfilename(defaultextension='.csv',initialfile='comparison_report.csv',filetypes=[('CSV','*.csv')]);
        if p:
            try: save_report(p,self.records)
            except OSError as e: messagebox.showerror('Report error',str(e))
    def refresh(self):
        self.preview.delete(*self.preview.get_children()); counts={}
        for r in self.records: counts[r.status]=counts.get(r.status,0)+1
        missing=[r for r in self.records if r.status=='MISSING']
        self.summary.configure(text=f'{len(self.records):,} phone files | '+ ' | '.join(f'{v:,} {k.lower()}' for k,v in counts.items())+f' | {sum(r.size for r in missing)/1e9:.2f} GB to copy')
        order={'UNREADABLE':0,'MISSING':1,'DUPLICATE ON PHONE':2,'COPIED':3,'BACKED UP BY COPY':4,'ALREADY BACKED UP':5}
        for r in sorted(self.records,key=lambda r:order.get(r.status,9))[:500]: self.preview.insert('','end',values=(r.status,r.phone,r.match))
    def poll(self):
        try:
            while True:
                kind,data=self.events.get_nowait()
                if kind=='log':
                    self.logbox.configure(state='normal'); self.logbox.insert('end',data+'\n'); self.logbox.see('end'); self.logbox.configure(state='disabled')
                elif kind=='progress':
                    n,total,msg=data; self.status.set(f'{msg} — {n:,} / {total:,}' if total else msg); self.bar.configure(maximum=max(total,1),value=n)
                elif kind=='done':
                    task,result,error=data; self.running=False
                    if task=='scan' and not error: self.scanned_adb,self.serial,self.records=result
                    if self.records: self.refresh()
                    self.set_buttons()
                    if error: self.status.set(error); messagebox.showwarning('Operation ended',error)
                    elif task=='copy': self.status.set('Copy finished. Review warnings and report: '+str(result)); messagebox.showinfo('Copy finished','Check the report for remaining MISSING entries.\n'+str(result))
                    else: self.status.set('Comparison finished. Review the counts and warnings before copying.')
        except queue.Empty: pass
        self.root.after(100,self.poll)
    def close(self):
        if self.running:
            self.cancel.set(); self.status.set('Cancelling safely; close again once finished.'); return
        self.root.destroy()

if __name__=='__main__':
    root=tk.Tk(); App(root); root.mainloop()
