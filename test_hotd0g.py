#!/usr/bin/env python3
"""test_hotd0g.py v3 — bookmark creation + block construction"""
import ctypes, os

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

NSString = objc.objc_getClass(b'NSString')
NSURL = objc.objc_getClass(b'NSURL')

def ns_str(s):
    return call(ctypes.c_void_p, [ctypes.c_char_p], NSString,
                'stringWithUTF8String:', s.encode())

# --- load frameworks for later tests ---
dyld = ctypes.CDLL('/usr/lib/system/libdyld.dylib')
dyld.dlopen.restype = ctypes.c_void_p
dyld.dlopen.argtypes = [ctypes.c_char_p, ctypes.c_int]
for fw in [
    b'/System/Library/PrivateFrameworks/LinkMetadata.framework/LinkMetadata',
    b'/System/Library/PrivateFrameworks/LinkServices.framework/LinkServices',
    b'/System/Library/PrivateFrameworks/WorkflowKit.framework/WorkflowKit',
    b'/System/Library/PrivateFrameworks/VoiceShortcuts.framework/VoiceShortcuts',
    b'/System/Library/Frameworks/FileProvider.framework/FileProvider',
]:
    dyld.dlopen(fw, 2)

print("=" * 60, flush=True)
print("TEST 2 — bookmark creation", flush=True)
print("=" * 60, flush=True)

TARGETS = [
    "/private/var/mobile/Library",
    "/private/var/mobile/Library/Caches",
    "/private/var/mobile/Library/Preferences",
    "/private/var/mobile/Library/Mobile Documents/com~apple~CloudDocs",
    "/private/var/mobile/Media",
    "/private/var/mobile/Containers",
    "/private/var/mobile/Containers/Data/Application",
    "/private/var/mobile/Containers/Shared/AppGroup",
]

for target in TARGETS:
    print("\n--- %s ---" % target, flush=True)
    url = call(ctypes.c_void_p, [ctypes.c_void_p], NSURL,
               'fileURLWithPath:', ns_str(target))
    print("  NSURL: 0x%x" % (url or 0), flush=True)

    # NSError** out param
    err_ptr = ctypes.c_void_p(0)
    err_addr = ctypes.addressof(err_ptr)

    bm = call(ctypes.c_void_p,
              [ctypes.c_uint64, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p],
              url, 'bookmarkDataWithOptions:includingResourceValuesForKeys:relativeToURL:error:',
              0, None, None, err_addr)

    err_obj = ctypes.c_void_p.from_address(err_addr).value
    if bm:
        ln = call(ctypes.c_uint64, [], bm, 'length')
        print("  ★ BOOKMARK OK  len=%d" % ln, flush=True)
    else:
        print("  BOOKMARK FAIL  err_obj=0x%x" % (err_obj or 0), flush=True)

    if err_obj:
        try:
            dom = call(ctypes.c_void_p, [], err_obj, 'domain')
            code = call(ctypes.c_int64, [], err_obj, 'code')
            # domain is NSString -> print via UTF8String
            u8 = call(ctypes.c_char_p, [], dom, 'UTF8String')
            print("    domain: %s  code: %d" % (
                u8.decode(errors='replace') if u8 else "?", code), flush=True)
        except Exception as e:
            print("    err inspect: %r" % (e,), flush=True)

# --- BLOCK CONSTRUCTION TEST ---
print("\n" + "=" * 60, flush=True)
print("TEST 3 — block construction", flush=True)
print("=" * 60, flush=True)

libc = ctypes.CDLL('libSystem.dylib')
libc.dlsym.restype = ctypes.c_void_p
libc.dlsym.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
libc.malloc.restype = ctypes.c_void_p
libc.malloc.argtypes = [ctypes.c_size_t]

# Find _NSConcreteGlobalBlock isa
sym = libc.dlsym(ctypes.c_void_p(0xfffffffe), b'_NSConcreteGlobalBlock')
print("_NSConcreteGlobalBlock sym: 0x%x" % (sym or 0), flush=True)
if not sym:
    ctypes.CDLL('/usr/lib/system/libsystem_blocks.dylib')
    sym = libc.dlsym(ctypes.c_void_p(0xfffffffe), b'_NSConcreteGlobalBlock')
    print("  after dlopen blocks lib: 0x%x" % (sym or 0), flush=True)

if not sym:
    print("  FAIL: no global block isa", flush=True)
    raise SystemExit(1)

global_isa = ctypes.c_void_p.from_address(sym).value
print("  isa: 0x%x" % (global_isa or 0), flush=True)

# Callback: void (^)(id obj, NSUInteger idx, BOOL *stop)
CB_TYPE = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p,
                            ctypes.c_uint64, ctypes.c_void_p)
fired = [0]
def on_enum(blk, obj, idx, stop_ptr):
    fired[0] += 1
    print("  BLOCK FIRED idx=%d obj=0x%x" % (idx, obj or 0), flush=True)
    if idx >= 3 and stop_ptr:
        try:
            ctypes.c_bool.from_address(stop_ptr).value = True
        except Exception:
            pass

cb = CB_TYPE(on_enum)
cb_addr = ctypes.cast(cb, ctypes.c_void_p).value
print("  cb_addr: 0x%x" % cb_addr, flush=True)

# Descriptor: reserved(8) + size(8)
desc_mem = libc.malloc(16)
ctypes.memset(desc_mem, 0, 16)
ctypes.c_uint64.from_address(desc_mem + 8).value = 32

# Block: isa(8) + flags(4) + reserved(4) + invoke(8) + descriptor(8)
blk_mem = libc.malloc(32)
ctypes.memset(blk_mem, 0, 32)
ctypes.c_uint64.from_address(blk_mem + 0).value = global_isa
ctypes.c_uint32.from_address(blk_mem + 8).value = (1 << 28)  # BLOCK_IS_GLOBAL
ctypes.c_uint32.from_address(blk_mem + 12).value = 0
ctypes.c_uint64.from_address(blk_mem + 16).value = cb_addr
ctypes.c_uint64.from_address(blk_mem + 24).value = desc_mem
print("  block: 0x%x" % blk_mem, flush=True)

# Test with NSArray enumerateObjectsUsingBlock:
NSMutableArray = objc.objc_getClass(b'NSMutableArray')
NSNumber = objc.objc_getClass(b'NSNumber')

ma = call(ctypes.c_void_p, [], NSMutableArray, 'array')
for i in [100, 200, 300]:
    n = call(ctypes.c_void_p, [ctypes.c_int64], NSNumber, 'numberWithInt:', i)
    call(None, [ctypes.c_void_p], ma, 'addObject:', n)

print("\n[Test] enumerateObjectsUsingBlock:", flush=True)
call(None, [ctypes.c_void_p], ma, 'enumerateObjectsUsingBlock:', blk_mem)

print("callback fired %d times" % fired[0], flush=True)
if fired[0] > 0:
    print("\n★ TEST 3 PASS — block construction works", flush=True)
else:
    print("\n✗ TEST 3 FAIL — block did not fire", flush=True)

print("\n=== DONE ===", flush=True)
