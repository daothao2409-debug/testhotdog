#!/usr/bin/env python3
"""test_hotd0g.py v4 — block isa + construction (RTLD_DEFAULT fixed)"""
import ctypes

objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
objc.objc_getClass.restype = ctypes.c_void_p
objc.objc_getClass.argtypes = [ctypes.c_char_p]
objc.sel_registerName.restype = ctypes.c_void_p
objc.sel_registerName.argtypes = [ctypes.c_char_p]

MSG = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value

def _sel(s):
    return objc.sel_registerName(s.encode())

def call(restype, argtypes, obj, selname, *args):
    fn = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes)(MSG)
    return fn(obj, _sel(selname), *args)

libc = ctypes.CDLL('libSystem.dylib')
libc.dlsym.restype = ctypes.c_void_p
libc.dlsym.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
libc.malloc.restype = ctypes.c_void_p
libc.malloc.argtypes = [ctypes.c_size_t]
libc.free.argtypes = [ctypes.c_void_p]

dyld = ctypes.CDLL('/usr/lib/system/libdyld.dylib')
dyld.dlopen.restype = ctypes.c_void_p
dyld.dlopen.argtypes = [ctypes.c_char_p, ctypes.c_int]

print("=" * 60, flush=True)
print("TEST 3 v2 — block isa discovery + construction", flush=True)
print("=" * 60, flush=True)

print("\n[A] Load blocks library", flush=True)
h1 = dyld.dlopen(b'/usr/lib/system/libsystem_blocks.dylib', 2)
print("  dlopen libsystem_blocks: 0x%x" % (h1 or 0), flush=True)
h2 = dyld.dlopen(b'/usr/lib/libsystem_blocks.dylib', 2)
print("  dlopen alt: 0x%x" % (h2 or 0), flush=True)
blocks_h = h1 or h2

RTLD_DEFAULT = ctypes.c_void_p(0xFFFFFFFFFFFFFFFE)
print("\n[B] RTLD_DEFAULT = 0x%x" % (RTLD_DEFAULT.value or 0), flush=True)

print("\n[C] dlsym discovery", flush=True)
NAMES = [
    b'_NSConcreteGlobalBlock',
    b'__NSConcreteGlobalBlock',
    b'NSConcreteGlobalBlock',
    b'_NSConcreteStackBlock',
    b'__NSConcreteStackBlock',
    b'_NSConcreteMallocBlock',
    b'__NSConcreteMallocBlock',
]

global_isa = None
for name in NAMES:
    s_def = libc.dlsym(RTLD_DEFAULT, name)
    s_h = libc.dlsym(blocks_h, name) if blocks_h else 0
    print("  %-30s RTLD=0x%-14x handle=0x%-14x" % (
        name.decode(), s_def or 0, s_h or 0), flush=True)
    if b'Global' in name and (s_def or s_h) and global_isa is None:
        global_isa = s_def or s_h
        print("    ^ using as global_isa: 0x%x" % global_isa, flush=True)

print("\n[D] objc_getClass fallback", flush=True)
for cname in [b'__NSGlobalBlock__', b'__NSGlobalBlock',
              b'_NSConcreteGlobalBlock', b'NSBlock']:
    cls = objc.objc_getClass(cname)
    print("  %-30s -> 0x%x" % (cname.decode(), cls or 0), flush=True)
    if cls and global_isa is None:
        global_isa = cls
        print("    ^ using as global_isa: 0x%x" % global_isa, flush=True)

if not global_isa:
    print("\n✗ FATAL: no global block isa found", flush=True)
    raise SystemExit(1)

print("\n[E] Build block with isa=0x%x" % global_isa, flush=True)

CB_TYPE = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p,
                            ctypes.c_uint64, ctypes.c_void_p)
fired = [0]
def on_enum(blk, obj, idx, stop_ptr):
    fired[0] += 1
    print("  BLOCK FIRED idx=%d obj=0x%x" % (idx, obj or 0), flush=True)
    if idx >= 2 and stop_ptr:
        try:
            ctypes.c_bool.from_address(stop_ptr).value = True
        except Exception:
            pass

cb = CB_TYPE(on_enum)
cb_addr = ctypes.cast(cb, ctypes.c_void_p).value
print("  cb_addr: 0x%x" % cb_addr, flush=True)

desc_mem = libc.malloc(16)
ctypes.memset(desc_mem, 0, 16)
ctypes.c_uint64.from_address(desc_mem + 8).value = 32

blk_mem = libc.malloc(32)
ctypes.memset(blk_mem, 0, 32)
ctypes.c_uint64.from_address(blk_mem + 0).value = global_isa
ctypes.c_uint32.from_address(blk_mem + 8).value = (1 << 28)  # BLOCK_IS_GLOBAL
ctypes.c_uint32.from_address(blk_mem + 12).value = 0
ctypes.c_uint64.from_address(blk_mem + 16).value = cb_addr
ctypes.c_uint64.from_address(blk_mem + 24).value = desc_mem
print("  block: 0x%x" % blk_mem, flush=True)

print("\n[F] enumerateObjectsUsingBlock:", flush=True)
NSMutableArray = objc.objc_getClass(b'NSMutableArray')
NSNumber = objc.objc_getClass(b'NSNumber')
ma = call(ctypes.c_void_p, [], NSMutableArray, 'array')
for i in [100, 200, 300]:
    n = call(ctypes.c_void_p, [ctypes.c_int64], NSNumber, 'numberWithInt:', i)
    call(None, [ctypes.c_void_p], ma, 'addObject:', n)

call(None, [ctypes.c_void_p], ma, 'enumerateObjectsUsingBlock:', blk_mem)
print("callback fired %d times" % fired[0], flush=True)

if fired[0] > 0:
    print("\n★ TEST 3 PASS — block construction works", flush=True)
else:
    print("\n✗ TEST 3 FAIL — block didn't fire", flush=True)

print("\n=== DONE ===", flush=True)
