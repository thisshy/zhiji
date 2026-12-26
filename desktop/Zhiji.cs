using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.VisualBasic.ApplicationServices;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("知己")]
[assembly: AssemblyProduct("知己")]
[assembly: AssemblyDescription("知己 · 私人思考与记忆")]

namespace Zhiji
{
    internal static class Program
    {
        internal const string Home = "http://127.0.0.1:18417/";
        internal static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
        internal static readonly string Runtime = Path.Combine(Root, "_zhiji");
        internal static readonly string Data = Path.Combine(Root, "data");

        [STAThread]
        private static void Main(string[] args)
        {
            if (args.Length == 2 && args[0] == "--startup")
            {
                try { SetStartup(args[1]); }
                catch { Environment.ExitCode = 1; }
                return;
            }
            AppDomain.CurrentDomain.AssemblyResolve += LoadWebView;
            try
            {
                if (Array.IndexOf(args, "--quiet") >= 0)
                {
                    if (!Ready()) StartService();
                    return;
                }
                new DesktopApp().Run(args);
            }
            catch (Exception ex)
            {
                if (Array.IndexOf(args, "--close") < 0 && Array.IndexOf(args, "--quiet") < 0)
                    MessageBox.Show("无法打开知己。\n" + ex.GetBaseException().Message, "知己",
                                    MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        // Adjust only this user's own startup shortcut. Pinned shortcuts are independent.
        private static void SetStartup(string mode)
        {
            if (mode != "off" && mode != "tray" && mode != "window")
                throw new ArgumentException("Invalid startup mode");
            var path = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Startup), "知己.lnk");
            string exe = Application.ExecutablePath;
            dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            dynamic link = shell.CreateShortcut(path);
            if (File.Exists(path) && !string.Equals((string)link.TargetPath, exe, StringComparison.OrdinalIgnoreCase))
                throw new IOException("Unrelated startup shortcut");
            if (mode == "off")
            {
                if (File.Exists(path))
                {
                    File.Copy(path, Path.Combine(Data, "startup.previous.lnk"), true);
                    File.Delete(path);
                }
                return;
            }
            link.TargetPath = exe;
            link.WorkingDirectory = Root;
            link.Arguments = mode == "tray" ? "--quiet" : "";
            link.IconLocation = exe + ",0";
            link.Description = "知己";
            link.Save();
        }

        private static Assembly LoadWebView(object sender, ResolveEventArgs args)
        {
            string name = new AssemblyName(args.Name).Name;
            if (name != "Microsoft.Web.WebView2.Core" && name != "Microsoft.Web.WebView2.WinForms")
                return null;
            return Assembly.LoadFrom(Path.Combine(Runtime, name + ".dll"));
        }

        private static void StartService()
        {
            var start = new ProcessStartInfo(Path.Combine(Runtime, "ZhijiService.exe"), "--quiet")
            {
                UseShellExecute = false,
                WorkingDirectory = Root,
                CreateNoWindow = true
            };
            using (Process.Start(start)) { }
        }

        private static bool Ready()
        {
            var req = (HttpWebRequest)WebRequest.Create(Home + "api/hello");
            req.Proxy = null;
            req.AllowAutoRedirect = false;
            req.Timeout = req.ReadWriteTimeout = 800;
            req.Headers["X-Zhiji"] = "1";
            try
            {
                using (var reply = (HttpWebResponse)req.GetResponse())
                using (var reader = new StreamReader(reply.GetResponseStream()))
                    return reply.StatusCode == HttpStatusCode.OK && reader.ReadToEnd().Contains("\"name\":\"zhiji\"");
            }
            catch (WebException e)
            {
                if (e.Response != null) e.Response.Close();
                return false;
            }
        }

        internal static async Task Connect()
        {
            if (await Task.Run((Func<bool>)Ready)) return;
            StartService();
            var clock = Stopwatch.StartNew();
            while (clock.Elapsed.TotalSeconds < 25)
            {
                await Task.Delay(180);
                if (await Task.Run((Func<bool>)Ready)) return;
            }
            throw new TimeoutException("本机后台还没有就绪，请稍后重试。");
        }
    }

    // Windows forwards subsequent launches, including commands from the notification area.
    internal sealed class DesktopApp : WindowsFormsApplicationBase
    {
        public DesktopApp()
        {
            IsSingleInstance = true;
            EnableVisualStyles = true;
            ShutdownStyle = ShutdownMode.AfterMainFormCloses;
        }

        protected override bool OnStartup(StartupEventArgs args)
        {
            return !args.CommandLine.Contains("--close") && base.OnStartup(args);
        }

        protected override void OnCreateMainForm()
        {
            MainForm = new ReaderWindow(CommandLineArgs.Contains("--link"));
        }

        protected override void OnStartupNextInstance(StartupNextInstanceEventArgs args)
        {
            if (args.CommandLine.Contains("--close"))
            {
                args.BringToForeground = false;
                ((ReaderWindow)MainForm).StopFromTray();
                return;
            }
            args.BringToForeground = true;
            ((ReaderWindow)MainForm).BringBack(args.CommandLine.Contains("--link"));
            base.OnStartupNextInstance(args);
        }
    }

    internal sealed class ReaderWindow : Form
    {
        private static readonly string StateFile = Path.Combine(Program.Data, "window.txt");
        private readonly Label notice = new Label();
        private readonly Image mark;
        private readonly Button retry = new Button();
        private WebView2 view;
        private bool showPhoneLink;
        private bool loaded;
        private bool maximized;
        private bool stopping;
        private static readonly string ClosedSignal = Path.Combine(Program.Root, "app", "window.closed");

        [DllImport("user32.dll")]
        private static extern bool ShowWindow(IntPtr window, int command);

        public ReaderWindow(bool openLink)
        {
            File.Delete(ClosedSignal);
            showPhoneLink = openLink;
            Text = "知己";
            Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            StartPosition = FormStartPosition.Manual;
            AutoScaleMode = AutoScaleMode.None;
            // Match Windows during the short interval before WebView2 can read the app's own theme.
            bool dark = false;
            try
            {
                dark = object.Equals(Microsoft.Win32.Registry.GetValue(
                    @"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                    "AppsUseLightTheme", 1), 0);
            }
            catch (System.Security.SecurityException) { }
            catch (UnauthorizedAccessException) { }
            BackColor = dark ? Color.FromArgb(15, 27, 33) : Color.FromArgb(248, 248, 244);
            ForeColor = dark ? Color.FromArgb(147, 220, 196) : Color.FromArgb(16, 103, 84);
            Font = new Font("Microsoft YaHei UI", 11);
            MinimumSize = new Size(680, 460);
            RestoreBoundsFromDisk();

            notice.Dock = DockStyle.Fill;
            notice.TextAlign = ContentAlignment.MiddleCenter;
            string path = Path.Combine(Program.Runtime, "web", "icon-192.png");
            if (File.Exists(path))
            {
                using (var source = Image.FromFile(path)) mark = new Bitmap(source);
                notice.Paint += PaintMark;
            }
            Controls.Add(notice);
            retry.Text = "重试";
            retry.Visible = false;
            retry.Size = new Size(110, 42);
            retry.FlatStyle = FlatStyle.Flat;
            retry.Click += async (s, e) => await OpenAsync();
            Controls.Add(retry);
            retry.BringToFront();
            Resize += (s, e) => {
                if (WindowState != FormWindowState.Minimized)
                    maximized = WindowState == FormWindowState.Maximized;
                retry.Location = new Point((ClientSize.Width - retry.Width) / 2, ClientSize.Height / 2 + 54);
            };
            Shown += async (s, e) => await OpenAsync();
        }

        private void PaintMark(object sender, PaintEventArgs e)
        {
            int size = (int)Math.Round(62 * e.Graphics.DpiX / 96.0);
            var box = new Rectangle((notice.ClientSize.Width - size) / 2,
                notice.ClientSize.Height / 2 - size - size / 2, size, size);
            e.Graphics.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
            e.Graphics.DrawImage(mark, box);
        }

        internal void BringBack(bool link)
        {
            if (WindowState == FormWindowState.Minimized) ShowWindow(Handle, 9);
            Activate();
            if (!link) return;
            showPhoneLink = true;
            if (loaded) OpenPhoneLink();
        }

        private void OpenPhoneLink()
        {
            showPhoneLink = false;
            view.CoreWebView2.Navigate(Program.Home + "#link");
        }

        private async Task OpenAsync()
        {
            loaded = false;
            retry.Visible = false;
            notice.Text = "正在打开知己…";
            if (view != null) view.Dispose();
            try
            {
                Directory.CreateDirectory(Program.Data);
                CoreWebView2Environment.SetLoaderDllFolderPath(Program.Runtime);
                var control = new WebView2 { Dock = DockStyle.Fill, DefaultBackgroundColor = BackColor };
                view = control;
                Controls.Add(control);
                control.SendToBack();
                var environment = CoreWebView2Environment.CreateAsync(null, Path.Combine(Program.Data, "WebView2"));
                await Task.WhenAll(environment, Program.Connect());
                if (IsDisposed) return;
                await control.EnsureCoreWebView2Async(await environment);
                if (IsDisposed) return;
                var web = control.CoreWebView2;
                web.Settings.IsStatusBarEnabled = false;
                web.Settings.AreDevToolsEnabled = false;
                web.Settings.AreBrowserAcceleratorKeysEnabled = false;
                web.Settings.IsBuiltInErrorPageEnabled = false;
                web.Settings.IsWebMessageEnabled = false;
                web.Settings.AreHostObjectsAllowed = false;
                web.NewWindowRequested += (s, e) => e.Handled = true;
                web.NavigationStarting += (s, e) => {
                    if (!e.Uri.StartsWith(Program.Home, StringComparison.OrdinalIgnoreCase))
                        e.Cancel = true;
                };
                web.NavigationCompleted += (s, e) => {
                    if (e.IsSuccess)
                    {
                        loaded = true;
                        control.BringToFront();
                        control.Focus();
                        if (showPhoneLink) OpenPhoneLink();
                    }
                    else if (e.WebErrorStatus != CoreWebView2WebErrorStatus.OperationCanceled)
                        Failed("暂时无法显示知己，请重试。");
                };
                web.ProcessFailed += (s, e) => {
                    if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited ||
                        e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited)
                        Failed("阅读窗口已中断，请重试。");
                };
                web.Navigate(Program.Home);
            }
            catch (WebView2RuntimeNotFoundException)
            {
                Failed("请安装 Microsoft Edge WebView2 运行时后重试。");
            }
            catch (Exception e)
            {
                Failed("知己没有成功打开。\n" + e.GetBaseException().Message);
            }
        }

        private void Failed(string reason)
        {
            if (IsDisposed || Disposing) return;
            loaded = false;
            notice.Text = reason;
            notice.BringToFront();
            retry.Location = new Point((ClientSize.Width - retry.Width) / 2, ClientSize.Height / 2 + 54);
            retry.Visible = true;
            retry.BringToFront();
        }

        private void RestoreBoundsFromDisk()
        {
            var screen = Screen.FromPoint(Cursor.Position).WorkingArea;
            float scale;
            using (var g = Graphics.FromHwnd(IntPtr.Zero)) scale = g.DpiX / 96f;
            int w = Math.Min((int)(1300 * scale), screen.Width - 64);
            int h = Math.Min((int)(900 * scale), screen.Height - 40);
            Bounds = new Rectangle(screen.Left + (screen.Width - w) / 2, screen.Top + (screen.Height - h) / 2, w, h);
            if (!File.Exists(StateFile)) return;
            try
            {
                int[] v = Array.ConvertAll(File.ReadAllText(StateFile).Split(','), int.Parse);
                if (v.Length != 5 || v[2] < MinimumSize.Width || v[3] < MinimumSize.Height) return;
                var saved = new Rectangle(v[0], v[1], v[2], v[3]);
                var area = Screen.FromRectangle(saved).WorkingArea;
                if (!area.IntersectsWith(saved)) return;
                saved.Width = Math.Min(area.Width, saved.Width);
                saved.Height = Math.Min(area.Height, saved.Height);
                saved.X = Math.Max(area.Left, Math.Min(saved.X, area.Right - saved.Width));
                saved.Y = Math.Max(area.Top, Math.Min(saved.Y, area.Bottom - saved.Height));
                Bounds = saved;
                maximized = v[4] == 1;
                if (maximized) WindowState = FormWindowState.Maximized;
            }
            catch (IOException) { }
            catch (FormatException) { }
            catch (OverflowException) { }
        }

        internal void StopFromTray()
        {
            stopping = true;
            Close();
        }

        protected override void OnFormClosed(FormClosedEventArgs e)
        {
            Rectangle r = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
            try
            {
                File.WriteAllText(StateFile, string.Join(",", r.X, r.Y, r.Width, r.Height, maximized ? 1 : 0));
                if (!stopping && e.CloseReason == CloseReason.UserClosing)
                    File.WriteAllText(ClosedSignal, "closed");
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            notice.Paint -= PaintMark;
            if (mark != null) mark.Dispose();
            base.OnFormClosed(e);
        }
    }
}
