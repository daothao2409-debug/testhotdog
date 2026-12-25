#!/usr/bin/env python3
"""test_hotd0g.py v10 — call original cb directly + ObjC invoke"""
import ctypes, os, sys, faulthandler

FH = os.path.expanduser("~/Documents/v10_fh.txt")
try: faulthandler.enable(file=open(FH, "w"))
except: pass

MARKER = os.path.expanduser("~/Documents/v10_marker.txt")
try: os.unlink(MARKER)
except: pass

def log(m):
    try: os.write(2, (m + "\n").encode())
    except: pass
    try:
        with open(MARKER, "a") as f: f.write(m + "\n"); f.flush()
    except: pass

log("v10 start")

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

# Build block
CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint64, ctypes.c_void_p)
fired = []
def on_enum(blk, obj, idx, stop_ptr):
    fired.append(idx)
    log("  CB fired idx=%d obj=0x%x" % (idx, to_int(obj)))

cb = CB(on_enum)                                # original CFUNCTYPE object
cb_addr = to_int(ctypes.cast(cb, ctypes.c_void_p))

desc = libc.malloc(16)
desc_addr = to_int(desc)
ctypes.c_uint64.from_address(desc_addr).value = 0
ctypes.c_uint64.from_address(desc_addr + 8).value = 32

blk = libc.malloc(32)
blk_addr = to_int(blk)
ctypes.c_uint64.from_address(blk_addr + 0).value = gb
ctypes.c_uint32.from_address(blk_addr + 8).value = (1 << 28)
ctypes.c_uint32.from_address(blk_addr + 12).value = 0
ctypes.c_uint64.from_address(blk_addr + 16).value = cb_addr
ctypes.c_uint64.from_address(blk_addr + 24).value = desc_addr
log("blk: 0x%x invoke=0x%x" % (blk_addr, cb_addr))

# STAGE A: call ORIGINAL cb object directly (no recreated CFUNCTYPE)
log("")
log("STAGE A: call original cb object directly")
try:
    cb(blk_addr, 0x11111111, 42, 0)
    log("  fired=%d (expect 1)" % len(fired))
except Exception as e:
    log("  EXC: %r" % (e,))

# STAGE B: ObjC invoke via enumerateObjectsUsingBlock:
log("")
log("STAGE B: enumerateObjectsUsingBlock (ObjC invoke)")
try:
    NSMutableArray = objc.objc_getClass(b'NSMutableArray')
    NSNumber = objc.objc_getClass(b'NSNumber')
    ma = send(ctypes.c_void_p, [], NSMutableArray, 'array')
    for i in [100, 200, 300]:
        n = send(ctypes.c_void_p, [ctypes.c_int64], NSNumber, 'numberWithInt:', i)
        send(None, [ctypes.c_void_p], ma, 'addObject:', n)

    fired.clear()
    send(None, [ctypes.c_void_p], ma, 'enumerateObjectsUsingBlock:', blk_addr)
    log("  fired=%d (expect 3)" % len(fired))
    if len(fired) > 0:
        log("  ✓✓✓ FULL BLOCK WORKS — ready for XPC")
except Exception as e:
    log("  EXC: %r" % (e,))

log("")
log("v10 done")
