#!/usr/bin/env python3
"""test_hotd0g.py v8 — block construction + staged tests"""
import ctypes, os, sys, faulthandler

# faulthandler -> file (survives crash)
FH = os.path.expanduser("~/Documents/v8_fh.txt")
try:
    faulthandler.enable(file=open(FH, "w"))
except Exception:
    pass

MARKER = os.path.expanduser("~/Documents/v8_marker.txt")
try: os.unlink(MARKER)
except: pass

def log(msg):
    try: os.write(2, (msg + "\n").encode())
    except: pass
    try:
        with open(MARKER, "a") as f:
            f.write(msg + "\n"); f.flush()
    except: pass

log("v8 start")

# Load blocks runtime (before any block class access)
try:
    ctypes.CDLL('/usr/lib/system/libsystem_blocks.dylib')
    log("blocks lib loaded")
except Exception as e:
    log("blocks lib fail: %r" % (e,))

objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
objc.objc_getClass.restype = ctypes.c_void_p
objc.objc_getClass.argtypes = [ctypes.c_char_p]
objc.sel_registerName.restype = ctypes.c_void_p
objc.sel_registerName.argtypes = [ctypes.c_char_p]

MSG = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
log("objc_msgSend: 0x%x" % MSG)

def to_int(p):
    if p is None: return 0
    if isinstance(p, int): return p
    try:
        v = p.value
        return 0 if v is None else int(v)
    except:
        return 0

def send(ret, argtypes, obj, selname, *args):
    fn = ctypes.CFUNCTYPE(ret, ctypes.c_void_p, ctypes.c_void_p, *argtypes)(MSG)
    return fn(obj, objc.sel_registerName(selname.encode()), *args)

libc = ctypes.CDLL('libSystem.dylib')
libc.malloc.restype = ctypes.c_void_p
libc.malloc.argtypes = [ctypes.c_size_t]

gb_cls = to_int(objc.objc_getClass(b'__NSGlobalBlock__'))
log("gb_cls: 0x%x" % gb_cls)
if not gb_cls:
    log("FATAL: no __NSGlobalBlock__ class")
    sys.exit(1)

log("")
log("STAGE 1: construct block")

CB_TYPE = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p,
                            ctypes.c_uint64, ctypes.c_void_p)
fired = []

def on_enum(blk, obj, idx, stop_ptr):
    fired.append(idx)
    log("  CB fired idx=%d obj=0x%x" % (idx, to_int(obj)))
    if stop_ptr:
        try:
            ctypes.c_bool.from_address(stop_ptr).value = True
        except Exception:
            pass

cb = CB_TYPE(on_enum)
cb_addr = to_int(ctypes.cast(cb, ctypes.c_void_p))
log("cb_addr: 0x%x" % cb_addr)

# Global block descriptor: reserved(8) + size(8) = 16 bytes
desc = libc.malloc(16)
desc_addr = to_int(desc)
ctypes.c_uint64.from_address(desc_addr + 0).value = 0
ctypes.c_uint64.from_address(desc_addr + 8).value = 32
log("desc: 0x%x" % desc_addr)

# Block layout arm64: isa(8) + flags(4) + reserved(4) + invoke(8) + descriptor(8) = 32
blk = libc.malloc(32)
blk_addr = to_int(blk)
ctypes.c_uint64.from_address(blk_addr + 0).value = gb_cls
ctypes.c_uint32.from_address(blk_addr + 8).value = (1 << 28)  # BLOCK_IS_GLOBAL
ctypes.c_uint32.from_address(blk_addr + 12).value = 0
ctypes.c_uint64.from_address(blk_addr + 16).value = cb_addr
ctypes.c_uint64.from_address(blk_addr + 24).value = desc_addr
log("blk: 0x%x (isa=0x%x invoke=0x%x)" % (blk_addr, gb_cls, cb_addr))

log("")
log("STAGE 2: [blk class] — verify isa")
try:
    cls = send(ctypes.c_void_p, [], blk_addr, 'class')
    cls_int = to_int(cls)
    log("  [blk class] = 0x%x (expect 0x%x)" % (cls_int, gb_cls))
    if cls_int == gb_cls:
        log("  ✓ isa valid — block constructable")
    else:
        log("  ✗ class mismatch")
except Exception as e:
    log("  EXC: %r" % (e,))

log("")
log("STAGE 3: direct callback invoke (bypass ObjC)")
try:
    cb_direct = CB_TYPE(cb_addr)
    cb_direct(blk_addr, 0x11111111, 42, 0)
    log("  fired=%d (expect 1)" % len(fired))
except Exception as e:
    log("  EXC: %r" % (e,))

log("")
log("STAGE 4: enumerateObjectsUsingBlock:")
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
        log("  ✓ FULL BLOCK CONSTRUCTION PASS")
    else:
        log("  ✗ block did not fire — need BLOCK_HAS_SIGNATURE")
except Exception as e:
    log("  EXC: %r" % (e,))

log("")
log("v8 done")
