// Package main implements the Android client's optional, app-scoped Tailscale
// connection. It never installs routes, runs a VPN service or opens a web proxy.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/netip"
	"net/url"
	"os"
	"path"
	"slices"
	"strings"
	"sync"
	"time"

	"tailscale.com/client/local"
	"tailscale.com/envknob"
	"tailscale.com/ipn/ipnstate"
	"tailscale.com/tsnet"
	"tailscale.com/types/logger"
)

// The activity supplies the two build-time addresses. The web UI can only
// choose a role and a relative API path. Credentials and login stay native.
type command struct {
	Action  string
	Dir     string
	Name    string
	Desktop string
	Laptop  string
	Device  string
	Path    string
	Body    string
}

type link struct {
	server *tsnet.Server
	local  *local.Client
	client *http.Client
	hosts  map[string]string
}

var (
	mu      sync.Mutex
	current *link
	tailnet = netip.MustParsePrefix("100.64.0.0/10")
)

func main() {}

func start(c command) *link {
	mu.Lock()
	defer mu.Unlock()
	if current != nil {
		return current
	}
	if c.Dir == "" || !strings.HasPrefix(c.Name, "zhiji-android-") {
		return nil
	}
	// Android app processes do not have a writable HOME or /tmp.
	// tsnet still initializes its local state directory with uploads disabled.
	if os.MkdirAll(c.Dir, 0700) != nil || os.Setenv("TS_LOGS_DIR", c.Dir) != nil {
		return nil
	}
	envknob.SetNoLogsNoSupport()
	s := &tsnet.Server{Dir: c.Dir, Hostname: c.Name, UserLogf: logger.Discard, Logf: logger.Discard}
	l, err := s.LocalClient()
	if err != nil {
		s.Close()
		return nil
	}
	client := s.HTTPClient()
	client.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	current = &link{s, l, client, map[string]string{"desktop": c.Desktop, "laptop": c.Laptop}}
	return current
}

func shutdown() {
	mu.Lock()
	defer mu.Unlock()
	if current != nil {
		current.client.CloseIdleConnections()
		current.server.Close()
		current = nil
	}
}

// Never let an unknown destination fall through to the system's default route.
func trustedHost(base string, st *ipnstate.Status) bool {
	u, err := url.Parse(base)
	if err != nil || st == nil || st.Self == nil || st.Self.UserID == 0 {
		return false
	}
	ip, err := netip.ParseAddr(u.Hostname())
	if err != nil || !tailnet.Contains(ip) || base != "http://"+ip.String()+":18418" {
		return false
	}
	for _, p := range st.Peer {
		if p != nil && p.UserID == st.Self.UserID && slices.Contains(p.TailscaleIPs, ip) {
			return true
		}
	}
	return false
}

func allowedPath(raw string) bool {
	u, err := url.ParseRequestURI(raw)
	return err == nil && !u.IsAbs() && u.Host == "" && strings.HasPrefix(u.Path, "/api/") &&
		path.Clean(u.Path) == u.Path && !strings.ContainsAny(u.Path, "\\\r\n\x00")
}

func result(code int, data []byte) []byte {
	return append([]byte(fmt.Sprintf("%03d", code)), data...)
}

func state(name, login string) []byte {
	data, _ := json.Marshal(map[string]string{"state": name, "login": login})
	return result(200, data)
}

func (l *link) process(c command) []byte {
	ctx, cancel := context.WithTimeout(context.Background(), 4*time.Second)
	defer cancel()
	st, err := l.local.Status(ctx)
	if err != nil {
		return result(503, nil)
	}
	if st.BackendState != "Running" && c.Action != "state" {
		return result(503, nil)
	}
	if st.AuthURL != "" && st.BackendState != "Running" {
		return state("login", st.AuthURL)
	}
	if st.BackendState == "NeedsMachineAuth" {
		return state("pending", "")
	}
	if st.BackendState != "Running" {
		return state("connecting", "")
	}
	base := l.hosts[c.Device]
	if !trustedHost(base, st) {
		if c.Action == "state" {
			return state("noPeer", "")
		}
		return result(503, nil)
	}
	if c.Action == "state" {
		return state("ready", "")
	}
	if c.Action != "api" || !allowedPath(c.Path) || len(c.Body) > 150000 {
		return result(403, nil)
	}
	method := http.MethodGet
	if c.Body != "" {
		method = http.MethodPost
	}
	// Bound handshakes independently of slow model responses.
	timeout := 20 * time.Second
	if method == http.MethodPost {
		timeout = 12 * time.Minute
	}
	if strings.HasPrefix(c.Path, "/api/state") {
		timeout = 8 * time.Second
	}
	op, stop := context.WithTimeout(context.Background(), timeout)
	defer stop()
	req, err := http.NewRequestWithContext(op, method, base+c.Path, strings.NewReader(c.Body))
	if err != nil {
		return result(400, nil)
	}
	req.Header.Set("X-Zhiji", "1")
	if method == http.MethodPost {
		req.Header.Set("Content-Type", "application/json")
	}
	resp, err := l.client.Do(req)
	if err != nil {
		return result(502, nil)
	}
	defer resp.Body.Close()
	if resp.StatusCode >= 300 && resp.StatusCode < 400 {
		return result(502, nil)
	}
	const max = 32 << 20
	body, err := io.ReadAll(io.LimitReader(resp.Body, max+1))
	if err != nil || len(body) > max {
		return result(502, nil)
	}
	if resp.StatusCode == 200 {
		mime := "application/json"
		if strings.HasPrefix(c.Path, "/api/export/weekly/") {
			mime = "text/markdown"
		} else if strings.HasPrefix(c.Path, "/api/export/") {
			mime = "text/html"
		}
		if !strings.HasPrefix(resp.Header.Get("Content-Type"), mime) {
			return result(502, nil)
		}
	}
	return result(resp.StatusCode, body)
}

func dispatch(data []byte) []byte {
	var c command
	if len(data) > 1024*1024 || json.Unmarshal(data, &c) != nil {
		return result(400, nil)
	}
	switch c.Action {
	case "stop":
		shutdown()
		return result(200, nil)
	case "state":
		l := start(c)
		if l == nil {
			return state("failed", "")
		}
		return l.process(c)
	case "api":
		mu.Lock()
		l := current
		mu.Unlock()
		if l == nil {
			return result(503, nil)
		}
		return l.process(c)
	default:
		return result(400, nil)
	}
}
