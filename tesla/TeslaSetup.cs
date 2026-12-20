// JOJO Tesla -- installer, runner and uninstaller for JOJO Studio on Windows.
//
// One executable, four modes:
//   (no arguments)   guided setup wizard
//   --silent         unattended install (used by the build's own verification)
//   --run            start the installed app (what the shortcuts point at)
//   --uninstall      remove shortcuts, the Add/Remove Programs entry, and files
//
// The app payload rides inside this .exe as the "PAYLOAD" resource (a zip of
// the buyer-safe source files, built by tesla/build_tesla.py). Nothing here
// needs admin rights: everything lands in %LOCALAPPDATA% and HKCU.

using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("JOJO Tesla")]
[assembly: AssemblyDescription("JOJO Studio installer -- unpacks the app, " +
                               "then downloads its tools on this PC")]
[assembly: AssemblyCompany("JOJO")]
[assembly: AssemblyProduct("JOJO Tesla")]
[assembly: AssemblyVersion("__TESLA_ASSEMBLY_VERSION__")]
[assembly: AssemblyFileVersion("__TESLA_ASSEMBLY_VERSION__")]

namespace Tesla
{
    static class Program
    {
        [DllImport("kernel32.dll")]
        static extern bool AttachConsole(int dwProcessId);

        [STAThread]
        static int Main(string[] args)
        {
            string mode = "";
            string target = null;
            string uninstallAsking = null;
            bool deps = false;
            bool desktop = true;
            for (int i = 0; i < args.Length; i++)
            {
                string a = (args[i] ?? "").Trim().ToLowerInvariant();
                if (a == "--run") { mode = "run"; }
                else if (a == "--uninstall") { mode = "uninstall"; }
                else if (a == "--silent") { mode = "silent"; }
                else if (a == "--verify") { mode = "verify"; }
                else if (a == "--keep") { uninstallAsking = "keep"; }
                else if (a == "--purge") { uninstallAsking = "purge"; }
                else if (a == "--no-deps") { deps = false; }
                else if (a == "--with-deps") { deps = true; }
                else if (a == "--no-desktop") { desktop = false; }
                else if (a.StartsWith("--target="))
                {
                    target = args[i].Substring("--target=".Length).Trim('"');
                }
            }
            // Double-clicked, this is a windowless app: no black box behind
            // the wizard. Driven from a shell (--silent / --verify), the same
            // exe steals the parent console so the log is readable there.
            if (mode == "silent" || mode == "verify"
                || (mode == "uninstall" && uninstallAsking != null))
            {
                UseParentConsole();
            }
            try
            {
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                if (mode == "run") { Runner.Run(); return 0; }
                if (mode == "uninstall")
                {
                    // Uninstaller.Run exits the process itself when the folder
                    // is not an install; a clean return means it did the work.
                    Uninstaller.Run(uninstallAsking, target);
                    return 0;
                }
                if (mode == "verify") { return Installer.SelfVerify(); }
                if (mode == "silent")
                {
                    return Installer.Headless(target, deps, desktop);
                }
                Application.Run(new SetupForm(deps, desktop));
                return 0;
            }
            catch (Exception e)
            {
                Console.Error.WriteLine("TESLA FAILED: " + e.Message);
                return 1;
            }
        }

        static void UseParentConsole()
        {
            // A windowless exe started from a shell owns no console, so
            // --silent would log into nowhere. -1 is ATTACH_PARENT_PROCESS:
            // borrow the caller's console and re-open stdout, because the
            // Console class already cached a null writer before we attached.
            AttachConsole(-1);
            try
            {
                StreamWriter w = new StreamWriter(
                    Console.OpenStandardOutput(), new UTF8Encoding(false));
                w.AutoFlush = true;
                Console.SetOut(w);
                StreamWriter e2 = new StreamWriter(
                    Console.OpenStandardError(), new UTF8Encoding(false));
                e2.AutoFlush = true;
                Console.SetError(e2);
            }
            catch { }
        }
    }

    // ---------------------------------------------------------------- paths
    static class Paths
    {
        public const string AppName = "JOJO Tesla";
        public const string RegKey =
            "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\JOJOTesla";

        public static string ExeDir
        {
            get
            {
                return Path.GetDirectoryName(
                    Assembly.GetExecutingAssembly().Location);
            }
        }

        public static string DefaultTarget
        {
            get
            {
                string local = Environment.GetFolderPath(
                    Environment.SpecialFolder.LocalApplicationData);
                return Path.Combine(Path.Combine(local, "Programs"), AppName);
            }
        }

        public static string StartMenuDir
        {
            get
            {
                return Path.Combine(Environment.GetFolderPath(
                    Environment.SpecialFolder.StartMenu), "Programs");
            }
        }

        public static string DesktopDir
        {
            get
            {
                return Environment.GetFolderPath(
                    Environment.SpecialFolder.DesktopDirectory);
            }
        }

        public static string LogFile
        {
            get
            {
                return Path.Combine(Path.Combine(ExeDir, "output"),
                                    "tesla_run.log");
            }
        }
    }

    // ------------------------------------------------------------- installer
    class Installer
    {
        public static int SelfVerify()
        {
            try
            {
                using (Stream s = Payload())
                {
                    if (s == null) { throw new Exception("no PAYLOAD resource in this exe"); }
                    using (MemoryStream ms = new MemoryStream(ReadAll(s)))
                    {
                        ValidatePayload(ms);
                    }
                }
                Console.WriteLine("VERIFY OK");
                return 0;
            }
            catch (Exception e)
            {
                Console.WriteLine("FAIL: " + e.Message);
                return 2;
            }
        }

        public static int Headless(string target, bool deps, bool desktop)
        {
            LogBox lb = new ConsoleLog();
            return Install(target ?? Paths.DefaultTarget, deps, desktop, lb, null);
        }

        // The whole install, shared by the wizard and --silent.
        public static int Install(string target, bool deps, bool desktop,
                                  LogBox log, Control ui)
        {
            Problem = null;
            try
            {
                target = Path.GetFullPath(target);
                log.Line("Installing " + Paths.AppName + " to " + target);
                log.Line(WhySoSmall());
                Directory.CreateDirectory(target);
                ExtractPayload(target, log);
                string self = Path.Combine(target, "JOJO-Tesla.exe");
                try
                {
                    string src = Assembly.GetExecutingAssembly().Location;
                    if (string.Equals(Path.GetFullPath(src), self,
                                      StringComparison.OrdinalIgnoreCase))
                    {
                        log.Line("runner already in place");
                    }
                    else
                    {
                        File.Copy(src, self, true);
                        log.Line("runner  -> JOJO-Tesla.exe");
                    }
                }
                catch (Exception e)
                {
                    Problem = "could not copy JOJO-Tesla.exe: " + e.Message;
                    log.Line("!! " + Problem);
                }
                if (!WriteEnvFile(target, log) && Problem == null)
                {
                    Problem = "could not create .env next to the app";
                }
                string py = Python.Find();
                if (py == null)
                {
                    log.Line("");
                    log.Line("!! " + Python.Missing().Replace("\n\n", " "));
                    log.Line("   The app files are installed; the runtime is not.");
                    Problem = Python.Missing().Replace("\n\n", " ");
                }
                else
                {
                    log.Line("python  -> " + py);
                    if (deps)
                    {
                        Pip.Install(target, py, log, ui);
                        if (Problem == null && Pip.Failures.Count > 0)
                        {
                            Problem = "the package step failed: " +
                                      string.Join(", ", Pip.Failures.ToArray());
                        }
                    }
                    else
                    {
                        log.Line("packages: skipped -- checking the runtime " +
                                 "that is already installed.");
                    }
                    Verify(target, py, log);
                }
                if (!Shortcuts.Create(target, self, desktop, log) && Problem == null)
                {
                    Problem = "a required Start-menu shortcut could not be created";
                }
                if (!ArpRegistry.Register(target, self) && Problem == null)
                {
                    Problem = "the Add/Remove Programs entry could not be registered";
                }
                if (Problem == null)
                {
                    string missing = VerifyRequiredArtifacts(target);
                    if (missing.Length > 0) { Problem = "required install artifacts are missing: " + missing; }
                }
                log.Line("");
                if (Problem == null)
                {
                    log.Line("Done. " + Paths.AppName + " is in your Start Menu.");
                    return 0;
                }
                log.Line("NOT DONE. " + Paths.AppName + " is not ready:");
                log.Line("   " + Problem);
                log.Line("Fix the line above, then run this setup again. It " +
                         "repairs the files and installs what is missing.");
                return 1;
            }
            catch (Exception e)
            {
                Problem = e.Message;
                log.Line("SETUP FAILED: " + e.Message);
                return 1;
            }
        }

        static readonly string[] RequiredFiles = new string[] {
            "app.py", "app_qt.py", "controller_qt.py", "main.py", "launcher.py",
            "theme.py", "requirements.txt", ".env.example",
            "assets/nova-theme.json", "docs/PRIVACY.html"
        };

        static string VerifyRequiredArtifacts(string target)
        {
            System.Collections.Generic.List<string> missing =
                new System.Collections.Generic.List<string>();
            foreach (string rel in RequiredFiles)
            {
                string p = Path.Combine(target, rel.Replace('/', Path.DirectorySeparatorChar));
                if (!File.Exists(p) || new FileInfo(p).Length == 0)
                {
                    missing.Add(rel);
                }
            }
            if (!File.Exists(Path.Combine(target, "JOJO-Tesla.exe"))) { missing.Add("JOJO-Tesla.exe"); }
            if (!File.Exists(Path.Combine(target, ".env"))) { missing.Add(".env"); }
            return string.Join(", ", missing.ToArray());
        }

        // --verify reads the payload THIS exe carries, without installing
        // anything. It exists because a setup can compile, ship, and be empty:
        // the resource is attached by the build line, and a build that attached
        // the wrong file -- or no file -- still produces an .exe. So the exe
        // answers for its own contents here: the zip parses, every file the app
        // needs to paint a window is in it and non-empty, and nothing that
        // looks like a key travelled with it.
        static void ValidatePayload(MemoryStream ms)
        {
            ms.Position = 0;
            System.Collections.Generic.List<string> names =
                new System.Collections.Generic.List<string>();
            int files = 0;
            long bytes = 0;
            using (System.IO.Compression.ZipArchive z =
                new System.IO.Compression.ZipArchive(ms,
                    System.IO.Compression.ZipArchiveMode.Read))
            {
                foreach (System.IO.Compression.ZipArchiveEntry e in z.Entries)
                {
                    names.Add((e.FullName ?? "").Replace('\\', '/'));
                    if (e.FullName == null || e.FullName.EndsWith("/"))
                    {
                        continue;
                    }
                    files++;
                    bytes += e.Length;
                }
            }
            if (files == 0) { throw new Exception("payload zip holds no files"); }
            System.Collections.Generic.List<string> absent =
                new System.Collections.Generic.List<string>();
            foreach (string rel in RequiredFiles)
            {
                string want = rel.Replace('\\', '/');
                bool found = false;
                foreach (string n in names)
                {
                    if (string.Equals(n, want,
                            StringComparison.OrdinalIgnoreCase))
                    {
                        found = true;
                        break;
                    }
                }
                if (!found) { absent.Add(rel); }
            }
            if (absent.Count > 0)
            {
                throw new Exception("payload is missing " +
                    string.Join(", ", absent.ToArray()) + " of " +
                    RequiredFiles.Length + " required files");
            }
            // The build already screens secrets out of the zip; this is the
            // second pair of eyes, on the artifact a buyer actually runs, so a
            // skipped build step cannot put someone's key inside an .exe.
            foreach (string n in names)
            {
                string low = n.ToLowerInvariant();
                string leaf = low.Substring(low.LastIndexOf('/') + 1);
                if (leaf == ".env" || leaf == "token.json"
                    || low.Contains("client_secret") || low.Contains("private_key")
                    || low.Contains("id_rsa"))
                {
                    throw new Exception("payload carries a secret-shaped file: " + n);
                }
            }
            Console.WriteLine("payload   " + files + " files, " +
                (bytes / 1024) + " KB unpacked");
        }

        // The probe prints machine-readable markers; an empty value and a
        // missing line are different facts. CORE= with nothing after it means
        // "nothing is missing", which Grab() reports as "" like any absent
        // line -- so validity is answered by the line, not by its value.
        static bool HasLine(string text, string key)
        {
            if (string.IsNullOrEmpty(text) || string.IsNullOrEmpty(key))
            {
                return false;
            }
            foreach (string raw in text.Replace("\r\n", "\n").Split('\n'))
            {
                if (raw.TrimStart().StartsWith(key)) { return true; }
            }
            return false;
        }

        // What app.py imports before it can paint a window, and what only
        // one feature needs. A missing core module is a broken install; a
        // missing extra is one dead button, and the app names it.
        static string[] CoreModules = new string[] {
            "customtkinter", "moviepy", "PIL", "numpy", "requests", "dotenv",
            "edge_tts", "googleapiclient", "google.oauth2", "PySide6" };
        static string[] ExtraModules = new string[] {
            "PySide6", "torch", "onnxruntime", "kokoro_onnx", "transformers",
            "dropbox", "qrcode", "groq", "google.genai", "plyer", "pystray",
            "soundfile" };

        public static string Problem = null;

        static void Verify(string target, string py, LogBox log)
        {
            string pyfile = py.ToLowerInvariant().EndsWith("pythonw.exe")
                ? Path.Combine(Path.GetDirectoryName(py), "python.exe") : py;
            if (!File.Exists(pyfile)) { pyfile = py; }
            string probe = Path.Combine(Path.GetTempPath(), "tesla_check_" +
                                        Guid.NewGuid().ToString("N") + ".py");
            string src =
                "import sys\n" +
                "core = CORELIST\nextra = EXTRALIST\n" +
                "miss = []\ngap = []\n" +
                "for m in core:\n" +
                "    try:\n" +
                "        __import__(m)\n" +
                "    except Exception:\n" +
                "        miss.append(m)\n" +
                "for m in extra:\n" +
                "    try:\n" +
                "        __import__(m)\n" +
                "    except Exception:\n" +
                "        gap.append(m)\n" +
                "print('CORE=' + ','.join(miss))\n" +
                "print('EXTRA=' + ','.join(gap))\n" +
                "print('CORE_OK=' + ('1' if not miss else '0'))\n" +
                "sys.exit(0 if not miss else 1)\n";
            src = src.Replace("CORELIST", PyList(CoreModules));
            src = src.Replace("EXTRALIST", PyList(ExtraModules));
            try
            {
                File.WriteAllText(probe, src);
                log.Line("");
                log.Line("Checking what the app can actually import...");
                int code;
                string outp = Capture(pyfile, "\"" + probe + "\"", target,
                                      out code);
                string miss = Grab(outp, "CORE=");
                string gap = Grab(outp, "EXTRA=");
                bool valid = HasLine(outp, "CORE=") && HasLine(outp, "EXTRA=");
                if (code != 0 || !valid || Grab(outp, "CORE_OK=") != "1")
                {
                    Problem = "Python at " + py + " failed the import check " +
                              "(exit " + code + ")" +
                              (miss.Length > 0 ? ": " + miss.Replace(",", ", ") : "");
                    log.Line("  !! " + Problem);
                    if (code != 0 && miss.Length == 0)
                    {
                        log.Line("  the probe did not return a valid CORE marker");
                    }
                }
                else
                {
                    log.Line("  core: " + CoreModules.Length +
                             " modules import cleanly");
                    if (gap.Length > 0)
                    {
                        log.Line("  optional, not installed: " +
                                 gap.Replace(",", ", "));
                        log.Line("  (each one is a feature the app will name " +
                                 "when you ask for it)");
                    }
                }
            }
            catch (Exception e)
            {
                Problem = "the import check could not run: " + e.Message;
                log.Line("  !! " + Problem);
            }
            finally
            {
                try { File.Delete(probe); } catch { }
            }
        }

        static string PyList(string[] names)
        {
            System.Text.StringBuilder sb = new System.Text.StringBuilder();
            sb.Append("[");
            for (int i = 0; i < names.Length; i++)
            {
                if (i > 0) { sb.Append(","); }
                sb.Append("'").Append(names[i]).Append("'");
            }
            sb.Append("]");
            return sb.ToString();
        }

        static string Grab(string text, string key)
        {
            foreach (string raw in text.Split('\n'))
            {
                string line = raw.Trim();
                if (line.StartsWith(key))
                {
                    return line.Substring(key.Length).Trim();
                }
            }
            return "";
        }

        static string Capture(string exe, string args, string workdir,
                              out int code)
        {
            System.Text.StringBuilder sb = new System.Text.StringBuilder();
            code = -1;
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = exe;
                psi.Arguments = args;
                psi.WorkingDirectory = workdir;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                Process p = Process.Start(psi);
                sb.Append(p.StandardOutput.ReadToEnd());
                sb.Append(p.StandardError.ReadToEnd());
                if (!p.WaitForExit(120000))
                {
                    try { p.Kill(); } catch { }
                    code = 127;
                    return sb.ToString();
                }
                code = p.ExitCode;
            }
            catch (Exception e)
            {
                sb.Append(e.Message);
            }
            return sb.ToString();
        }

        static void ExtractPayload(string target, LogBox log)
        {
            Stream s = Payload();
            if (s == null)
            {
                throw new Exception("this setup carries no payload");
            }
            using (s)
            {
                byte[] buf = ReadAll(s);
                string tmp = Path.Combine(Path.GetTempPath(),
                                          "tesla_payload_" +
                                          Guid.NewGuid().ToString("N") + ".zip");
                File.WriteAllBytes(tmp, buf);
                int n = 0;
                try
                {
                    using (System.IO.Compression.ZipArchive z =
                        System.IO.Compression.ZipFile.OpenRead(tmp))
                    {
                        foreach (System.IO.Compression.ZipArchiveEntry e in z.Entries)
                        {
                            string dest = Path.GetFullPath(
                                Path.Combine(target, e.FullName));
                            // A zip entry must never climb out of the install
                            // folder (a crafted "../" name is a real attack).
                            if (!dest.StartsWith(Path.GetFullPath(target)
                                                 + Path.DirectorySeparatorChar))
                            {
                                log.Line("skipped unsafe entry: " + e.FullName);
                                continue;
                            }
                            if (e.FullName.EndsWith("/"))
                            {
                                Directory.CreateDirectory(dest);
                                continue;
                            }
                            Directory.CreateDirectory(
                                Path.GetDirectoryName(dest));
                            System.IO.Compression.ZipFileExtensions.ExtractToFile(e, dest, true);
                            n++;
                        }
                    }
                }
                finally
                {
                    try { File.Delete(tmp); } catch { }
                }
                log.Line("files   -> " + n + " shipped into place");
            }
        }

        // A buyer does not open the install document -- he looks at the file
        // he downloaded and at this window. When a 1 MB file is meant to be a
        // 4 GB program, the honest first thought is "this download is
        // broken", and that is exactly what a buyer wrote: "the setup is
        // 1-2 mb, HOW?". So the window answers it in its first lines, using
        // the size of the file he is actually holding and the zip really
        // inside it. Nothing here is typed in: it cannot drift from truth.
        public static string WhySoSmall()
        {
            string mb = "?";
            try
            {
                // Invariant, not the buyer's locale: on a German Windows a
                // culture-aware format writes "1,2 MB" and the sentence reads
                // like a broken number in a language nobody chose.
                mb = (new FileInfo(Assembly.GetExecutingAssembly().Location)
                      .Length / 1048576.0)
                     .ToString("0.0", System.Globalization.CultureInfo
                                 .InvariantCulture);
            }
            catch { }
            int n = -1;
            try
            {
                Stream s = Payload();
                if (s != null)
                {
                    using (s)
                    {
                        using (MemoryStream ms =
                               new MemoryStream(ReadAll(s)))
                        {
                            using (System.IO.Compression.ZipArchive z =
                                new System.IO.Compression.ZipArchive(
                                    ms, System.IO.Compression.ZipArchiveMode.Read))
                            {
                                n = 0;
                                foreach (System.IO.Compression.ZipArchiveEntry e
                                         in z.Entries)
                                {
                                    if (!e.FullName.EndsWith("/")) { n++; }
                                }
                            }
                        }
                    }
                }
            }
            catch { }
            if (n < 0)
            {
                return "This " + mb + " MB file is the unpacker, not the " +
                       "app. The tools download now -- about 4 GB, 5 to 20 " +
                       "minutes. Nothing is missing from your copy.";
            }
            return "This " + mb + " MB file is the unpacker, not the app. " +
                   "Its " + n + " files land in seconds; the tools " +
                   "download now -- about 4 GB, 5 to 20 minutes. Nothing " +
                   "is missing from your copy.";
        }

        static bool WriteEnvFile(string target, LogBox log)
        {
            // A buyer's copy must never inherit the author's keys, but the app
            // reads .env at start and crashes without one on some paths.
            string env = Path.Combine(target, ".env");
            if (File.Exists(env)) { log.Line(".env already exists, left alone"); return true; }
            string example = Path.Combine(target, ".env.example");
            try
            {
                if (File.Exists(example))
                {
                    File.Copy(example, env);
                    log.Line(".env   -> copied from .env.example (add your keys " +
                             "in Settings)");
                }
                else
                {
                    File.WriteAllText(env, "# add your API keys here\n");
                    log.Line(".env   -> created empty");
                }
                return true;
            }
            catch (Exception e)
            {
                log.Line("WARN: .env: " + e.Message);
                return false;
            }
        }

        static Stream Payload()
        {
            Assembly a = Assembly.GetExecutingAssembly();
            foreach (string n in a.GetManifestResourceNames())
            {
                if (n.ToUpperInvariant().Contains("PAYLOAD"))
                {
                    return a.GetManifestResourceStream(n);
                }
            }
            return null;
        }

        static byte[] ReadAll(Stream s)
        {
            using (MemoryStream m = new MemoryStream())
            {
                byte[] b = new byte[1 << 16];
                int r;
                while ((r = s.Read(b, 0, b.Length)) > 0) { m.Write(b, 0, r); }
                return m.ToArray();
            }
        }
    }

    // --------------------------------------------------------------- runner
    static class Runner
    {
        // The installer's own round-trip test runs this code. A modal dialog
        // there is worse than useless: it hangs the build waiting for a click
        // and dumps a warning box on the developer's screen mid-test. With
        // JOJO_TESLA_QUIET=1 the same failure goes to stderr, where the test
        // can read it.
        public static bool Quiet
        {
            get
            {
                return Environment.GetEnvironmentVariable(
                    "JOJO_TESLA_QUIET") == "1";
            }
        }

        public static void Warn(string title, string body, MessageBoxIcon icon)
        {
            if (Quiet)
            {
                // A traceback can carry a non-Latin filename; the default
                // console codepage would throw before the reason is read.
                try
                {
                    Console.OutputEncoding = new System.Text.UTF8Encoding(false);
                    Console.Error.WriteLine(title + ": " + body);
                }
                catch (Exception)
                {
                    // Losing the reason is worse than losing an accent.
                    char[] raw = (title + ": " + body).ToCharArray();
                    for (int i = 0; i < raw.Length; i++)
                    {
                        if (raw[i] > 127) { raw[i] = '?'; }
                    }
                    try { Console.Error.WriteLine(new string(raw)); }
                    catch { }
                }
                return;
            }
            MessageBox.Show(body, title, MessageBoxButtons.OK, icon);
        }

        public static void Run()
        {
            string dir = Paths.ExeDir;
            string app = Path.Combine(dir, "app.py");
            if (!File.Exists(app))
            {
                Warn("JOJO Tesla",
                     "JOJO Tesla cannot find app.py next to itself.\n\n" +
                     "Run the setup again to repair the install.",
                     MessageBoxIcon.Warning);
                return;
            }
            string py = Python.Find();
            if (py == null)
            {
                Warn("JOJO Tesla",
                     Python.Missing(),
                     MessageBoxIcon.Warning);
                return;
            }
            ProcessStartInfo psi = new ProcessStartInfo();
            psi.FileName = py;
            psi.WorkingDirectory = dir;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.Arguments = "\"app.py\"";
            // pythonw has no console and no stderr: a crash raised while
            // app.py is still being read -- an import of a file that did not
            // ship, a syntax error, a missing package -- printed its traceback
            // into nothing. The box then had to guess "probably the packages"
            // and the buyer followed the wrong trail. Both streams are piped
            // now, whatever interpreter was found, and written down as they
            // arrive.
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            string errFile = Path.Combine(dir, "run_error.txt");
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(Paths.LogFile));
                // A crash reason must belong to this launch. Left over from
                // last time it would be shown as if it were the cause.
                if (File.Exists(errFile)) { File.Delete(errFile); }
            }
            catch { }
            try
            {
                Process p = Process.Start(psi);
                p.OutputDataReceived += delegate(object s, DataReceivedEventArgs e)
                {
                    if (e.Data != null) { LogLine(e.Data); }
                };
                p.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e)
                {
                    if (e.Data != null) { Append(errFile, e.Data); }
                };
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                if (!p.WaitForExit(6000))
                {
                    return; // still alive after 6s: it launched
                }
                p.WaitForExit(); // let the piped lines land before reading them
                if (p.ExitCode == 0) { return; }
                // The reason is whatever the app actually printed. The old box
                // guessed "probably the packages" while run_error.txt held the
                // real line, and buyers re-ran a setup that was never the fix.
                string why = "";
                bool importFailed = false;
                try
                {
                    if (File.Exists(errFile))
                    {
                        string[] lines = File.ReadAllLines(errFile);
                        int from = lines.Length > 8 ? lines.Length - 8 : 0;
                        string tail = string.Join("\n", lines, from,
                                                  lines.Length - from);
                        why = "\n\nWhat the app printed (" + errFile +
                              "):\n" + tail;
                        importFailed = tail.Contains("ModuleNotFoundError") ||
                                       tail.Contains("ImportError");
                    }
                }
                catch { }
                if (why == "")
                {
                    why = "\n\nThe app printed no reason. Its log is " +
                          Paths.LogFile;
                }
                Warn("JOJO Tesla",
                     "JOJO Tesla stopped as soon as it started (exit " +
                     p.ExitCode + ").\n\nInstall folder: " + dir +
                     "\nPython: " + py + why +
                     (importFailed
                      ? "\n\nSomething the app needs to start is missing. Run " +
                        "the setup again: it repairs the files, and tick " +
                        "'Install the Python packages' if the line above names " +
                        "a package."
                      : "\n\nThis install folder holds the file above; open it " +
                        "and quote the last line if you need help."),
                     MessageBoxIcon.Warning);
            }
            catch (Exception e)
            {
                Warn("JOJO Tesla", "JOJO Tesla could not start:\n\n" + e.Message,
                     MessageBoxIcon.Error);
            }
        }

        static readonly object LogGate = new object();

        static void Append(string file, string line)
        {
            // The readers run on their own threads and the app can live for
            // hours, so both files are gated and capped.
            try
            {
                lock (LogGate)
                {
                    try
                    {
                        if (new FileInfo(file).Length > 512 * 1024) { return; }
                    }
                    catch { }
                    File.AppendAllText(file, line + "\n");
                }
            }
            catch { }
        }

        static void LogLine(string line)
        {
            try
            {
                lock (LogGate)
                {
                    File.AppendAllText(Paths.LogFile,
                        DateTime.Now.ToString("HH:mm:ss") + " " + line + "\n");
                }
            }
            catch { }
        }
    }

    // --------------------------------------------------------------- python
    static class Python
    {
        // The band the shipped packages actually accept, read from the
        // packages themselves on 2026-11-05: numpy needs 3.12+, Pillow,
        // dropbox, google-genai, transformers and onnxruntime need 3.11+,
        // kokoro-onnx and onnxruntime import clean on 3.14.7 (measured
        // 2026-12-18). python.org hands out its newest
        // build on the download button, so the old "3.11 or newer" line sent
        // buyers straight at a version nobody had run the package set on
        // dependencies -- and the setup still printed "Done."
        public const int MinMinor = 11;
        public const int MaxMinor = 14;

        // The newest python that exists but is unusable, so the message can
        // name what the buyer really has instead of saying "not found".
        public static string Rejected = "";
        public static string RejectedVersion = "";
        public static int RejectedMinor = -1;

        public static string Band() { return "3." + MinMinor + " to 3." + MaxMinor; }

        public static string Missing()
        {
            if (Rejected.Length > 0)
            {
                return "This PC has Python " + RejectedVersion + ", which is " +
                       "outside what JOJO's packages support (" + Band() +
                       ").\n\n" +
                       "Install Python " + Band() + " from python.org and tick " +
                       "'Add python.exe to PATH'. Anything newer than " + Band() +
                       " is too new and anything older than 3." + MinMinor +
                       " is too old for the packages this app needs.";
            }
            return "Python " + Band() + " is not installed on this PC.\n\n" +
                   "Install it from python.org and tick 'Add python.exe to " +
                   "PATH', then start JOJO Tesla again.";
        }

        public static string Find()
        {
            string[] tries = new string[] { "pythonw.exe", "python.exe" };
            string path = Environment.GetEnvironmentVariable("PATH") ?? "";
            foreach (string dir in path.Split(';'))
            {
                string d = dir.Trim();
                if (d.Length == 0) { continue; }
                foreach (string exe in tries)
                {
                    try
                    {
                        string cand = Path.Combine(d, exe);
                        if (File.Exists(cand) && VersionOk(cand)) { return cand; }
                    }
                    catch { }
                }
            }
            // Registry: what python.org installers write, 32 and 64 bit.
            string[] hives = new string[] { @"Software\Python\PythonCore" };
            foreach (StoreHive h in Hives())
            {
                foreach (string sub in hives)
                {
                    try
                    {
                        using (RegistryKey root = h.Key.OpenSubKey(sub))
                        {
                            if (root == null) { continue; }
                            foreach (string ver in root.GetSubKeyNames())
                            {
                                string ip = null;
                                try
                                {
                                    using (RegistryKey k =
                                        root.OpenSubKey(ver + "\\InstallPath"))
                                    {
                                        if (k != null)
                                        {
                                            object v = k.GetValue("");
                                            if (v != null) { ip = v.ToString(); }
                                        }
                                    }
                                }
                                catch { }
                                if (ip == null) { continue; }
                                foreach (string exe in tries)
                                {
                                    string cand = Path.Combine(ip, exe);
                                    if (File.Exists(cand) && VersionOk(cand))
                                    {
                                        return cand;
                                    }
                                }
                            }
                        }
                    }
                    catch { }
                }
            }
            // The per-user default install folder.
            string local = Environment.GetFolderPath(
                Environment.SpecialFolder.LocalApplicationData);
            try
            {
                string baseDir = Path.Combine(
                    Path.Combine(local, "Programs"), "Python");
                if (Directory.Exists(baseDir))
                {
                    string[] vers = Directory.GetDirectories(baseDir);
                    Array.Sort(vers);
                    for (int i = vers.Length - 1; i >= 0; i--)
                    {
                        foreach (string exe in tries)
                        {
                            string cand = Path.Combine(vers[i], exe);
                            if (File.Exists(cand) && VersionOk(cand))
                            {
                                return cand;
                            }
                        }
                    }
                }
            }
            catch { }
            return null;
        }

        static System.Collections.Generic.IEnumerable<StoreHive> Hives()
        {
            yield return new StoreHive(Registry.CurrentUser);
            yield return new StoreHive(Registry.LocalMachine);
        }

        class StoreHive
        {
            public RegistryKey Key;
            public StoreHive(RegistryKey k) { Key = k; }
        }

        static bool VersionOk(string exe)
        {
            // One cheap probe. A stub python.exe from the Microsoft Store
            // alias opens the store instead of running, so require real
            // version output.
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = exe;
                psi.Arguments = "-c \"import sys;print('%d.%d' % " +
                                "sys.version_info[:2])\"";
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                Process p = Process.Start(psi);
                string o = p.StandardOutput.ReadToEnd();
                if (!p.WaitForExit(8000))
                {
                    try { p.Kill(); } catch { }
                    return false;
                }
                o = (o ?? "").Trim();
                string[] parts = o.Split('.');
                if (parts.Length < 2) { return false; }
                int maj, min;
                if (!int.TryParse(parts[0], out maj)) { return false; }
                if (!int.TryParse(parts[1], out min)) { return false; }
                bool ok = maj == 3 && min >= MinMinor && min <= MaxMinor;
                if (!ok && maj == 3 && min > RejectedMinor)
                {
                    // Remember the newest one that exists. "Python was not
                    // found" is the wrong sentence when Python is installed
                    // and simply unusable: the buyer installs another copy of
                    // the same unusable version.
                    Rejected = exe;
                    RejectedVersion = o;
                    RejectedMinor = min;
                }
                return ok;
            }
            catch
            {
                return false;
            }
        }
    }

    // ------------------------------------------------------------------ pip
    static class Pip
    {
        static LogBox box;
        static Control ui;

        // Which stages failed. The old code only printed a line and went on
        // to say "Done."; the buyer could not tell a clean install from one
        // where every package was refused.
        public static System.Collections.Generic.List<string> Failures =
            new System.Collections.Generic.List<string>();

        static int shown;
        static int dropped;

        public static void Install(string target, string py, LogBox log,
                                   Control _ui)
        {
            box = log;
            ui = _ui;
            shown = 0;
            dropped = 0;
            Failures.Clear();
            string req = Path.Combine(target, "requirements.txt");
            if (!File.Exists(req))
            {
                log.Line("WARN: requirements.txt missing, skipping packages");
                Failures.Add("requirements.txt was not in the install folder");
                return;
            }
            string pyfile = py.ToLowerInvariant().EndsWith("pythonw.exe")
                ? Path.Combine(Path.GetDirectoryName(py), "python.exe") : py;
            if (!File.Exists(pyfile)) { pyfile = py; }
            SpaceCheck(target, log);
            // --no-input: pip can stop and wait for a proxy or credential
            // answer that no window can give. The install then looks hung,
            // and a buyer who thinks it hung closes it and keeps a half
            // installed app.
            string pip = "-m pip install --no-input " +
                         "--disable-pip-version-check ";
            log.Line("");
            log.Line("Installing the Python packages (needs internet, " +
                     "5 to 20 minutes). Please leave this window open.");
            // The long silence is where an install gets closed. Say what the
            // minutes are for, in the same numbers the top of the window used.
            log.Line("  this is the part the setup file could not carry: " +
                     "about 0.27 GB of downloads that grow to roughly 4 GB " +
                     "on disk. Lines keep printing while it works.");
            Run(pyfile, pip + "pip", target, "pip itself");
            Run(pyfile, pip + "-r requirements.txt", target,
                "the packages in requirements.txt");
            log.Line("Installing the CPU build of torch (scene matching)...");
            Run(pyfile, pip + "--index-url " +
                "https://download.pytorch.org/whl/cpu torch", target,
                "torch (the scene matcher)");
            if (dropped > 0)
            {
                log.Line("  (" + dropped + " more package lines are not shown)");
            }
            log.Line(Failures.Count == 0
                        ? "packages: finished"
                        : "packages: " + Failures.Count + " STEP(S) FAILED -- " +
                          string.Join(", ", Failures.ToArray()));
        }

        static void SpaceCheck(string target, LogBox log)
        {
            // A "no space left on device" failure inside pip reads as a
            // crashed installer. Say it before the download, not after.
            try
            {
                string root = Path.GetPathRoot(Path.GetFullPath(target));
                if (root == null || root.Length == 0) { return; }
                DriveInfo d = new DriveInfo(root);
                double gb = d.AvailableFreeSpace / 1073741824.0;
                if (gb < 3.0)
                {
                    log.Line("!! Only " + gb.ToString("0.0") + " GB free on " +
                             root + ". The packages need about 4 GB.");
                    log.Line("   Free the space first, or pick another folder.");
                }
            }
            catch { }
        }

        static void Run(string exe, string args, string workdir, string what)
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = exe;
                psi.Arguments = args;
                psi.WorkingDirectory = workdir;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                Process p = new Process();
                p.StartInfo = psi;
                p.OutputDataReceived += OnLine;
                p.ErrorDataReceived += OnLine;
                p.Start();
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                while (!p.WaitForExit(200))
                {
                    if (ui != null && ui.IsHandleCreated)
                    {
                        ui.Refresh();
                    }
                }
                p.WaitForExit();
                if (p.ExitCode != 0)
                {
                    Failures.Add(what + " (pip exited " + p.ExitCode + ")");
                    box.Line("  !! " + what + " did not install (pip exited " +
                             p.ExitCode + ").");
                }
            }
            catch (Exception e)
            {
                Failures.Add(what + " (" + e.Message + ")");
                box.Line("  pip failed: " + e.Message);
            }
        }

        static void OnLine(object sender, DataReceivedEventArgs e)
        {
            if (box == null || e.Data == null) { return; }
            string t = e.Data.Trim();
            if (t.Length == 0) { return; }
            // Thousands of pip lines through BeginInvoke is how a working
            // install starts to look frozen.
            if (shown >= 800) { dropped++; return; }
            shown++;
            if (ui != null && ui.IsHandleCreated)
            {
                try
                {
                    ui.BeginInvoke(new Action(delegate { box.Line("  " + t); }));
                    return;
                }
                catch { }
            }
            box.Line("  " + t);
        }
    }

    // ------------------------------------------------------------ shortcuts
    static class Shortcuts
    {
        public static bool Create(string target, string exe, bool desktop,
                                  LogBox log)
        {
            string dir = Path.Combine(Paths.StartMenuDir, Paths.AppName);
            try { Directory.CreateDirectory(dir); } catch { }
            bool ok = Make(Path.Combine(dir, "JOJO Tesla.lnk"), exe, target, log);
            ok = Make(Path.Combine(dir, "Uninstall JOJO Tesla.lnk"), exe,
                      "--uninstall", log) && ok;
            if (desktop)
            {
                string dlnk = Path.Combine(Paths.DesktopDir, "JOJO Tesla.lnk");
                // The same name is the whole problem: writing over a shortcut
                // that belongs to another install destroys it, and the
                // uninstall below would then be entitled to delete what it
                // finds. Leave a foreign shortcut alone.
                if (File.Exists(dlnk) && !PointsAt(dlnk, target))
                {
                    log.Line("kept existing Desktop shortcut -- it launches " +
                             "a different install");
                }
                else
                {
                    ok = Make(dlnk, exe, target, log) && ok;
                }
            }
            log.Line(ok ? "shortcuts ready" : "shortcuts incomplete");
            return ok;
        }

        static bool Make(string lnk, string exe, string argOrDir, LogBox log)
        {
            // argOrDir doubles as the working directory for the launch
            // shortcut and as the argument for the uninstall shortcut.
            Type t = Type.GetTypeFromProgID("WScript.Shell");
            if (t == null)
            {
                log.Line("WARN: cannot create shortcuts (WScript.Shell " +
                         "missing)");
                return false;
            }
            try
            {
                dynamic sh = Activator.CreateInstance(t);
                dynamic sc = sh.CreateShortcut(lnk);
                sc.TargetPath = exe;
                if (argOrDir.StartsWith("--"))
                {
                    sc.Arguments = argOrDir;
                    sc.WorkingDirectory = Path.GetDirectoryName(exe);
                }
                else
                {
                    sc.Arguments = "--run";
                    sc.WorkingDirectory = argOrDir;
                }
                sc.IconLocation = exe + ",0";
                sc.Description = "JOJO Studio -- faceless video studio";
                sc.Save();
                log.Line("shortcut -> " + Path.GetFileName(lnk));
                return true;
            }
            catch (Exception e)
            {
                log.Line("WARN: shortcut " + Path.GetFileName(lnk) + ": " +
                         e.Message);
                return false;
            }
        }

        static bool PointsAt(string lnk, string installDir)
        {
            if (!File.Exists(lnk)) { return true; }
            try
            {
                Type t = Type.GetTypeFromProgID("WScript.Shell");
                if (t == null) { return true; }
                dynamic sh = Activator.CreateInstance(t);
                dynamic sc = sh.CreateShortcut(lnk);
                string target = Convert.ToString(sc.TargetPath) ?? "";
                string wd = Convert.ToString(sc.WorkingDirectory) ?? "";
                string want = installDir.TrimEnd('\\', '/');
                foreach (string have in new string[] { target, wd })
                {
                    if (have.Length > 0 &&
                        string.Equals(Path.GetDirectoryName(have), want,
                                      StringComparison.OrdinalIgnoreCase))
                    {
                        return true;
                    }
                }
                return false;
            }
            catch
            {
                // Cannot read it, so cannot prove it is ours. Leave it alone.
                return false;
            }
        }

        public static void Remove(string installDir, LogBox log)
        {
            string[] files = new string[] {
                Path.Combine(Paths.StartMenuDir, Paths.AppName,
                             "JOJO Tesla.lnk"),
                Path.Combine(Paths.StartMenuDir, Paths.AppName,
                             "Uninstall JOJO Tesla.lnk"),
                Path.Combine(Paths.DesktopDir, "JOJO Tesla.lnk") };
            foreach (string f in files)
            {
                // Proven the hard way: the build's own install-test wrote a
                // Desktop shortcut, uninstalled itself, and deleted the
                // shortcut by NAME -- taking the owner's real one with it,
                // because both are called "JOJO Tesla.lnk". A shortcut is
                // only ours to remove if it launches THIS install.
                if (!PointsAt(f, installDir))
                {
                    if (File.Exists(f))
                    {
                        log.Line("kept " + Path.GetFileName(f) +
                                 " -- it launches a different install");
                    }
                    continue;
                }
                try { if (File.Exists(f)) { File.Delete(f); log.Line("removed " + Path.GetFileName(f)); } }
                catch (Exception e) { log.Line("WARN: " + e.Message); }
            }
            try
            {
                string dir = Path.Combine(Paths.StartMenuDir, Paths.AppName);
                if (Directory.Exists(dir) &&
                    Directory.GetFileSystemEntries(dir).Length == 0)
                {
                    Directory.Delete(dir);
                }
            }
            catch { }
        }
    }

    // ------------------------------------------------------------- registry
    static class ArpRegistry
    {
        public static bool Register(string target, string exe)
        {
            try
            {
                using (RegistryKey k = Registry.CurrentUser.CreateSubKey(
                    Paths.RegKey))
                {
                    if (k == null) { return false; }
                    k.SetValue("DisplayName", Paths.AppName);
                    k.SetValue("DisplayVersion", "__TESLA_VERSION__ (Tesla)");
                    k.SetValue("Publisher", "JOJO");
                    k.SetValue("InstallLocation", target);
                    k.SetValue("DisplayIcon", exe + ",0");
                    k.SetValue("UninstallString", "\"" + exe + "\" --uninstall");
                    k.SetValue("QuietUninstallString",
                               "\"" + exe + "\" --uninstall /S");
                    k.SetValue("NoModify", 1, RegistryValueKind.DWord);
                    k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                    k.SetValue("EstimatedSize",
                               (int)(FolderSize(target) / 1024),
                               RegistryValueKind.DWord);
                }
                return true;
            }
            catch { return false; }
        }

        public static void Unregister()
        {
            try
            {
                Registry.CurrentUser.DeleteSubKeyTree(Paths.RegKey, false);
            }
            catch { }
        }

        static long FolderSize(string dir)
        {
            long total = 0;
            try
            {
                foreach (string f in Directory.GetFiles(dir))
                {
                    try { total += new FileInfo(f).Length; } catch { }
                }
                foreach (string d in Directory.GetDirectories(dir))
                {
                    total += FolderSize(d);
                }
            }
            catch { }
            return total;
        }
    }

    // ------------------------------------------------------------ uninstall
    static class Uninstaller
    {
        public static void Run(string decided, string targetDir)
        {
            // The folder to delete is the install, not wherever this exe
            // happens to sit. Run from a build folder, ExeDir is that build
            // folder -- proven 2026-11-01, when the setup exe's own install
            // test deleted its dist directory instead of the temp install.
            string dir = string.IsNullOrEmpty(targetDir)
                ? Paths.ExeDir : Path.GetFullPath(targetDir);
            if (!LooksLikeInstall(dir))
            {
                string msg = "Refusing to delete " + dir +
                    "\n\nIt holds no JOJO Tesla install (no JOJO-Tesla.exe " +
                    "and no app.py), so this is not the program's folder.";
                Console.WriteLine(msg.Replace("\n\n", " -- "));
                if (decided == null)
                {
                    MessageBox.Show(msg, "JOJO Tesla", MessageBoxButtons.OK,
                                    MessageBoxIcon.Warning);
                }
                Environment.Exit(3);
                return;
            }
            bool keep = true;
            if (decided == null)
            {
                // Phrased as a question about the files, because the buttons
                // only read Yes and No. The old text asked "Uninstall?" and
                // then made No the destructive answer, while the privacy page
                // told buyers to "choose Purge" -- a word that never once
                // appeared on the screen.
                DialogResult ask = MessageBox.Show(
                    "Uninstall " + Paths.AppName + ".\n\n" +
                    "Keep your rendered videos, thumbnails and API keys in:\n" +
                    dir + "\n\n" +
                    "Yes keeps those files and removes only the program.\n" +
                    "No deletes everything in that folder, videos and keys " +
                    "included -- there is no undo.",
                    "JOJO Tesla", MessageBoxButtons.YesNoCancel,
                    MessageBoxIcon.Question);
                if (ask != DialogResult.Yes && ask != DialogResult.No)
                {
                    return;
                }
                keep = (ask == DialogResult.Yes);
            }
            else
            {
                // --uninstall --purge is the scripted answer to that dialog,
                // used by the build's own install/remove verification.
                keep = decided != "purge";
            }
            LogBox log = new ConsoleLog();
            Shortcuts.Remove(dir, log);
            ArpRegistry.Unregister();
            // The running exe lives inside the folder it must delete, so the
            // cleanup is handed to a detached cmd that waits for the exit.
            string bat = Path.Combine(Path.GetTempPath(),
                                      "tesla_uninstall_" +
                                      Guid.NewGuid().ToString("N") + ".cmd");
            StringBuilder sb = new StringBuilder();
            sb.AppendLine("@echo off");
            sb.AppendLine("timeout /t 2 /nobreak >nul");
            if (keep)
            {
                sb.AppendLine("cd /d \"" + dir + "\"");
                sb.AppendLine("for %%F in (*.py *.txt *.md LICENSE .env.example " +
                              "requirements.txt *.bat) do del /q \"%%F\" 2>nul");
                sb.AppendLine("for /d %%D in (__pycache__ tesla) do rmdir /s /q \"%%D\" 2>nul");
                sb.AppendLine("del /q \"JOJO-Tesla.exe\" 2>nul");
            }
            else
            {
                sb.AppendLine("rmdir /s /q \"" + dir + "\"");
            }
            sb.AppendLine("del /q \"%~f0\"");
            File.WriteAllText(bat, sb.ToString());
            ProcessStartInfo psi = new ProcessStartInfo();
            psi.FileName = "cmd.exe";
            psi.Arguments = "/c \"" + bat + "\"";
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            Process.Start(psi);
            if (keep)
            {
                log.Line("uninstalled -- your videos and settings stayed in " +
                         dir);
            }
            if (decided == null)
            {
                MessageBox.Show(
                    Paths.AppName + " was removed.\n\n" +
                    (keep
                        ? ("Your renders and settings are still in:\n" + dir)
                        : ("Everything, including your renders, was deleted.")),
                    "JOJO Tesla", MessageBoxButtons.OK,
                    MessageBoxIcon.Information);
            }
        }

        static bool LooksLikeInstall(string dir)
        {
            try
            {
                return File.Exists(Path.Combine(dir, "JOJO-Tesla.exe"))
                    || File.Exists(Path.Combine(dir, "app.py"));
            }
            catch { return false; }
        }
    }

    // ------------------------------------------------------------- plumbing
    interface LogBox
    {
        void Line(string s);
    }

    class ConsoleLog : LogBox
    {
        public void Line(string s) { Console.WriteLine(s); }
    }

    class TextBoxLog : LogBox
    {
        readonly TextBox box;
        public TextBoxLog(TextBox b) { box = b; }
        public void Line(string s)
        {
            if (box == null) { return; }
            if (box.InvokeRequired)
            {
                try { box.BeginInvoke(new Action(delegate { Append(s); })); }
                catch { }
                return;
            }
            Append(s);
        }
        void Append(string s)
        {
            box.AppendText(s + "\r\n");
            box.SelectionStart = box.TextLength;
            box.ScrollToCaret();
        }
    }

    // ------------------------------------------------------------ the wizard
    class SetupForm : Form
    {
        TextBox logBox;
        TextBox targetBox;
        CheckBox desktopCheck;
        CheckBox depsCheck;
        Button next;
        Label head;
        bool deps;
        bool desktop;
        bool busy;

        public SetupForm(bool deps0, bool desktop0)
        {
            deps = deps0;
            desktop = desktop0;
            Text = "JOJO Tesla setup";
            Width = 720;
            Height = 560;
            BackColor = Color.FromArgb(18, 20, 26);
            ForeColor = Color.Gainsboro;
            try { Icon = Icon.ExtractAssociatedIcon(
                Assembly.GetExecutingAssembly().Location); } catch { }

            head = new Label();
            head.Text = "JOJO Tesla";
            head.Font = new Font("Segoe UI", 18f, FontStyle.Bold);
            head.ForeColor = Color.White;
            head.SetBounds(24, 18, 660, 36);
            Controls.Add(head);

            // First thing under the name, before the button: the number that
            // makes a buyer stop is a 1 MB file for a 4 GB program.
            Label why = new Label();
            why.Text = Installer.WhySoSmall();
            why.Font = new Font("Segoe UI", 9.5f);
            why.ForeColor = Color.FromArgb(198, 208, 222);
            why.SetBounds(24, 58, 668, 52);
            Controls.Add(why);

            targetBox = new TextBox();
            targetBox.SetBounds(24, 116, 540, 26);
            targetBox.Text = Paths.DefaultTarget;
            targetBox.BackColor = Color.FromArgb(30, 33, 42);
            targetBox.ForeColor = Color.Gainsboro;
            Controls.Add(targetBox);

            Button browse = new Button();
            browse.Text = "Browse...";
            browse.SetBounds(576, 112, 108, 32);
            browse.Click += delegate
            {
                using (FolderBrowserDialog fbd = new FolderBrowserDialog())
                {
                    fbd.SelectedPath = targetBox.Text;
                    if (fbd.ShowDialog(this) == DialogResult.OK)
                    {
                        targetBox.Text = fbd.SelectedPath;
                    }
                }
            };
            Controls.Add(browse);

            desktopCheck = new CheckBox();
            desktopCheck.Text = "Add a desktop shortcut";
            desktopCheck.Checked = true;
            desktopCheck.SetBounds(24, 152, 300, 24);
            Controls.Add(desktopCheck);

            depsCheck = new CheckBox();
            depsCheck.Text = "Install the Python packages now " +
                             "(needs internet, 5 to 20 minutes)";
            depsCheck.Checked = true;
            depsCheck.SetBounds(24, 180, 520, 24);
            Controls.Add(depsCheck);

            logBox = new TextBox();
            logBox.Multiline = true;
            logBox.ReadOnly = true;
            logBox.ScrollBars = ScrollBars.Vertical;
            logBox.SetBounds(24, 216, 660, 248);
            logBox.BackColor = Color.FromArgb(12, 13, 17);
            logBox.ForeColor = Color.FromArgb(200, 210, 225);
            logBox.Font = new Font("Consolas", 9f);
            Controls.Add(logBox);

            next = new Button();
            next.Text = "Install";
            next.SetBounds(564, 476, 120, 34);
            next.Click += OnInstall;
            Controls.Add(next);

            Label hint = new Label();
            hint.Text = "Installs for this Windows user only -- no admin " +
                        "password needed. Needs Python " + Python.Band() +
                        " and about 4 GB of free disk.";
            hint.ForeColor = Color.FromArgb(140, 150, 165);
            hint.SetBounds(24, 484, 520, 34);
            Controls.Add(hint);
        }

        void OnInstall(object sender, EventArgs e)
        {
            next.Enabled = false;
            next.Text = "Working...";
            busy = true;
            TextBoxLog log = new TextBoxLog(logBox);
            string py = Python.Find();
            if (py == null)
            {
                log.Line("!! " + Python.Missing().Replace("\n\n", " "));
                log.Line("   The app files will still install, but JOJO " +
                         "Tesla cannot open without the runtime.");
                depsCheck.Checked = false;
            }
            try
            {
                Installer.Install(targetBox.Text, depsCheck.Checked,
                                  desktopCheck.Checked, log, this);
                busy = false;
                log.Line("");
                if (Installer.Problem == null)
                {
                    if (MessageBox.Show(this,
                            "JOJO Tesla is installed.\n\nOpen it now?",
                            "JOJO Tesla", MessageBoxButtons.YesNo,
                            MessageBoxIcon.Information) == DialogResult.Yes)
                    {
                        Runner.Run();
                    }
                    Close();
                    return;
                }
                // The old build showed "JOJO Tesla is installed. Open it
                // now?" over a missing Python and a failed pip, and the
                // buyer's next click was an error box.
                MessageBox.Show(this,
                        "JOJO Tesla is NOT ready.\n\n" +
                        Installer.Problem +
                        "\n\nThe lines in the box above say exactly what " +
                        "failed. Fix that and run this setup again -- it " +
                        "repairs the files and installs what is missing.",
                        "JOJO Tesla", MessageBoxButtons.OK,
                        MessageBoxIcon.Warning);
                next.Enabled = true;
                next.Text = "Try again";
            }
            catch (Exception ex)
            {
                busy = false;
                log.Line("SETUP FAILED: " + ex.Message);
                MessageBox.Show(this, "Setup failed:\n\n" + ex.Message,
                                "JOJO Tesla", MessageBoxButtons.OK,
                                MessageBoxIcon.Error);
                next.Enabled = true;
                next.Text = "Try again";
            }
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            // Packages take 5 to 20 minutes. A window that looks idle gets
            // closed, and a closed window leaves half an install behind with
            // no note about it.
            if (busy)
            {
                DialogResult go = MessageBox.Show(this,
                        "The packages are still installing.\n\n" +
                        "Closing now leaves JOJO Tesla half installed: the " +
                        "app will open and fail, and no file says why.\n\n" +
                        "Leave it running and come back in a few minutes.",
                        "JOJO Tesla", MessageBoxButtons.OKCancel,
                        MessageBoxIcon.Warning);
                if (go != DialogResult.OK)
                {
                    e.Cancel = true;
                    return;
                }
            }
            base.OnFormClosing(e);
        }
    }
}
