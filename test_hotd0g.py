cat > ~/Documents/v9.py << 'PYEOF'
#!/usr/bin/env python3
import ctypes, os, sys, faulthandler

FH = os.path.expanduser("~/Documents/v9_fh.txt")
try:
    faulthandler.enable(file=open(FH, "w"))
except: pass

MARKER = os.path.expanduser("~/Documents/v9_marker.txt")
try: os.unlink(MARKER)
except: pass

def log(m):
    try: os.write(2, (m + "\n").encode())
    except: pass
    try:
        with open(MARKER, "a") as f: f.write(m + "\n"); f.flush()
    except: pass

log("v9 start")

ctypes.CDLL('/usr/lib/system/libsystem_blocks.dylib')

objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
objc.objc_getClass.restype = ctypes.c_void_p
objc.objc_getClass.argtypes = [ctypes.c_char_p]
objc.sel_registerName.restype = ctypes.c_void_p
objc.sel_registerName.argtypes = [ctypes.c_char_p]
MSG = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value

def to_int(p):
    if p is None: return 0
    if isinstance(p, int): return p
    try:
        v = p.value
        return 0 if v is None else int(v)
    except: return 0

def send(ret, argtypes, obj, selname, *args):
    fn = ctypes.CFUNCTYPE(ret, ctypes.c_void_p, ctypes.c_void_p, *argtypes)(MSG)
    return fn(obj, objc.sel_registerName(selname.encode()), *args)

libc = ctypes.CDLL('libSystem.dylib')
libc.malloc.restype = ctypes.c_void_p
libc.malloc.argtypes = [ctypes.c_size_t]

gb = to_int(objc.objc_getClass(b'__NSGlobalBlock__'))
log("gb_cls: 0x%x" % gb)
if not gb:
    log("no gb class"); sys.exit(1)

# Build a "real" callback — required by block layout, but we won't call it
CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint64, ctypes.c_void_p)
def noop(*a): pass
cb = CB(noop)
cb_addr = to_int(ctypes.cast(cb, ctypes.c_void_p))

# Descriptor: reserved + size
desc = libc.malloc(16)
desc_addr = to_int(desc)
if not desc_addr:
    log("malloc desc fail"); sys.exit(1)
ctypes.c_uint64.from_address(desc_addr).value = 0
ctypes.c_uint64.from_address(desc_addr + 8).value = 32

# Block 32 bytes
blk = libc.malloc(32)
blk_addr = to_int(blk)
if not blk_addr:
    log("malloc blk fail"); sys.exit(1)
ctypes.c_uint64.from_address(blk_addr + 0).value = gb
ctypes.c_uint32.from_address(blk_addr + 8).value = (1 << 28)  # BLOCK_IS_GLOBAL
ctypes.c_uint32.from_address(blk_addr + 12).value = 0
ctypes.c_uint64.from_address(blk_addr + 16).value = cb_addr
ctypes.c_uint64.from_address(blk_addr + 24).value = desc_addr
log("block built isa=0x%x invoke=0x%x desc=0x%x" % (gb, cb_addr, desc_addr))

# --- Isolate: try ONLY reading isa via python (no objc_msgSend) ---
log("")
log("stage A: read isa directly via python (no ObjC)")
isa_read = ctypes.c_uint64.from_address(blk_addr).value
log("  isa read=0x%x match=%s" % (isa_read, isa_read == gb))

# --- Stage B: send class via objc_msgSend (this is the risky one) ---
log("")
log("stage B: [blk class] via objc_msgSend")
try:
    cls = send(ctypes.c_void_p, [], blk_addr, 'class')
    cls_int = to_int(cls)
    log("  [blk class] = 0x%x (expect 0x%x) match=%s" % (cls_int, gb, cls_int == gb))
except Exception as e:
    log("  EXC: %r" % (e,))

log("v9 done")
PYEOF
python3 -u ~/Documents/v9.py
