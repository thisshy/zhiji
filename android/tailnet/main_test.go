package main

import (
	"net/netip"
	"tailscale.com/ipn/ipnstate"
	"tailscale.com/types/key"
	"testing"
)

func TestOnlyKnownComputerInOwnTailnet(t *testing.T) {
	host := "http://100.64.0.9:18418"
	peer := &ipnstate.PeerStatus{UserID: 7, TailscaleIPs: []netip.Addr{netip.MustParseAddr("100.64.0.9")}}
	st := &ipnstate.Status{
		Self: &ipnstate.PeerStatus{UserID: 7},
		Peer: map[key.NodePublic]*ipnstate.PeerStatus{{}: peer},
	}
	if !trustedHost(host, st) {
		t.Fatal("owner's computer was not found")
	}
	for _, target := range []string{"http://100.64.0.8:18418", "http://100.64.0.9:18417",
		"http://127.0.0.1:18418", "http://other@100.64.0.9:18418", host + "/other", ""} {
		if trustedHost(target, st) {
			t.Errorf("unexpected destination: %s", target)
		}
	}
	peer.UserID = 8
	if trustedHost(host, st) || trustedHost(host, nil) {
		t.Fatal("foreign or unverified peer was allowed")
	}
}

func TestOnlyRelativeApiPaths(t *testing.T) {
	for _, target := range []string{"/api/state?since=f", "/api/search?q=%E6%96%87", "/api/talk", "/api/export/2026-02"} {
		if !allowedPath(target) {
			t.Error(target)
		}
	}
	for _, target := range []string{"/", "/api", "//example.org/api/state", "/api/../index.html",
		"/api/%2e%2e/secret", "/api/one%5ctwo", "http://100.64.0.9:18418/api/state"} {
		if allowedPath(target) {
			t.Error(target)
		}
	}
}
