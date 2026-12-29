//go:build android && cgo

package main

/*
#include <jni.h>
#include <stdlib.h>
#include <ifaddrs.h>
#include <netinet/in.h>
#include <net/if.h>

static void *address_bytes(struct sockaddr *addr) {
    if (addr->sa_family == AF_INET)
        return &((struct sockaddr_in*)addr)->sin_addr;
    return &((struct sockaddr_in6*)addr)->sin6_addr;
}
static jsize sizeOf(JNIEnv *env, jbyteArray input) {
    return (*env)->GetArrayLength(env, input);
}
static void readBytes(JNIEnv *env, jbyteArray input, jsize n, jbyte *dest) {
    (*env)->GetByteArrayRegion(env, input, 0, n, dest);
}
static jbyteArray writeBytes(JNIEnv *env, jsize n, jbyte *src) {
    jbyteArray output=(*env)->NewByteArray(env,n);
    if (output) (*env)->SetByteArrayRegion(env,output,0,n,src);
    return output;
}
*/
import "C"

import (
	"net"
	"runtime"
	"unsafe"

	"tailscale.com/net/netmon"
)

// Android restricts route netlink for ordinary apps. Use bionic's network
// interface API, including address masks, instead of querying netlink directly.
func androidInterfaces() ([]netmon.Interface, error) {
	var first *C.struct_ifaddrs
	if rc, err := C.getifaddrs(&first); rc != 0 {
		return nil, err
	}
	defer C.freeifaddrs(first)
	byName := map[string]int{}
	var all []netmon.Interface
	for item := first; item != nil; item = item.ifa_next {
		sa := item.ifa_addr
		if sa == nil || item.ifa_name == nil {
			continue
		}
		var size C.int
		switch sa.sa_family {
		case C.AF_INET:
			size = 4
		case C.AF_INET6:
			size = 16
		default:
			continue
		}
		name := C.GoString(item.ifa_name)
		index, ok := byName[name]
		if !ok {
			var flags net.Flags
			if item.ifa_flags&C.IFF_UP != 0 {
				flags |= net.FlagUp
			}
			if item.ifa_flags&C.IFF_LOOPBACK != 0 {
				flags |= net.FlagLoopback
			}
			if item.ifa_flags&C.IFF_RUNNING != 0 {
				flags |= net.FlagRunning
			}
			if item.ifa_flags&C.IFF_MULTICAST != 0 {
				flags |= net.FlagMulticast
			}
			if item.ifa_flags&C.IFF_POINTOPOINT != 0 {
				flags |= net.FlagPointToPoint
			}
			index = len(all)
			byName[name] = index
			all = append(all, netmon.Interface{Interface: &net.Interface{
				Name: name, Index: int(C.if_nametoindex(item.ifa_name)), Flags: flags, MTU: 1500}})
		}
		ip := net.IP(C.GoBytes(C.address_bytes(sa), size))
		mask := net.CIDRMask(int(size)*8, int(size)*8)
		if m := item.ifa_netmask; m != nil && m.sa_family == sa.sa_family {
			mask = net.IPMask(C.GoBytes(C.address_bytes(m), size))
		}
		all[index].AltAddrs = append(all[index].AltAddrs, &net.IPNet{IP: ip, Mask: mask})
	}
	return all, nil
}

func init() { netmon.RegisterInterfaceGetter(androidInterfaces) }

//export Java_io_github_thisshy_zhiji_Tailnet_call
func Java_io_github_thisshy_zhiji_Tailnet_call(env *C.JNIEnv, cls C.jclass, input C.jbyteArray) (out C.jbyteArray) {
	// Never unwind into Android when an embedded library fails to initialize.
	defer func() {
		if recover() != nil {
			out = 0
		}
	}()
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	n := C.sizeOf(env, input)
	if n <= 0 || n > 1024*1024 {
		return 0
	}
	payload := make([]byte, int(n))
	C.readBytes(env, input, n, (*C.jbyte)(unsafe.Pointer(&payload[0])))
	output := dispatch(payload)
	return C.writeBytes(env, C.jsize(len(output)), (*C.jbyte)(unsafe.Pointer(&output[0])))
}
