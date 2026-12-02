# Fornax（存在必要性）一键部署 · Windows 10/11 64 位
# 不需要 Python，不需要管理员权限。装到 %USERPROFILE%\DFY\Fornax，并在桌面和开始菜单建快捷方式。
# 再运行一次 = 更新/修复（断了的下载会续传，装好后删除安装包和旧版本，保留“输出”文件夹）。
param(
  [string]$InstallRoot = (Join-Path $env:USERPROFILE 'DFY\Fornax'),
  [switch]$NoLaunch,
  [switch]$NoShortcuts,
  [switch]$Repair
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}
$Owner = '0000000042'; $Repo = 'Fornax'; $Tag = 'v1.3.0'
$ArchiveSHA256 = 'BD797DDB7DA3A2AFE41E59618C7713309DECC5B9ED3669BF87C9502799ED0C16'
$Name  = 'Fornax 存在必要性'
$Dest  = [IO.Path]::GetFullPath($InstallRoot)
$Base  = "https://github.com/$Owner/$Repo/releases/download/$Tag"
$NeedGB = 1

# >>> dfy-install-common
function Say($m, $c = 'Cyan') { Write-Host $m -ForegroundColor $c }
function Get-Sha256([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash }
# 下载到 .part（curl 断点续传），校验 SHA-256 后才改成正式文件名；已有且校验通过就跳过，坏文件自动删掉重下。
function Fetch([string]$Url, [string]$Out, [string]$Sha256 = '') {
  if (Test-Path -LiteralPath $Out) {
    if (-not $Sha256 -or (Get-Sha256 $Out) -eq $Sha256) { Say "  已有 $(Split-Path $Out -Leaf)，跳过" 'DarkGray'; return }
    Remove-Item -LiteralPath $Out -Force
  }
  $dir = Split-Path $Out
  if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
  $part = "$Out.part"
  Say "  下载 $(Split-Path $Out -Leaf)"
  $curl = Join-Path $env:WINDIR 'System32\curl.exe'
  $ok = $false
  if (Test-Path -LiteralPath $curl) {
    & $curl -L --fail --retry 5 --retry-delay 3 -C - -# -o $part $Url
    $ok = ($LASTEXITCODE -eq 0)
  }
  if (-not $ok) { Invoke-WebRequest -Uri $Url -OutFile $part -UseBasicParsing }
  if ($Sha256 -and (Get-Sha256 $part) -ne $Sha256) {
    Remove-Item -LiteralPath $part -Force
    throw "下载的文件校验失败（已删除），请再运行一次 / Checksum mismatch, run again: $(Split-Path $Out -Leaf)"
  }
  Move-Item -Force -LiteralPath $part -Destination $Out
}
# 程序开着时覆盖文件会失败：先提示关闭
function Assert-NotRunning([string]$Process, [string]$Folder) {
  $open = @(Get-Process -Name $Process -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and $_.Path.StartsWith($Folder, [StringComparison]::OrdinalIgnoreCase) })
  if ($open.Count) { throw "$Process 正在运行，请先关闭它再安装 / Close $Process first, then run this again." }
}
# 装好后删掉下载的安装包（断网时留着 .part 以便续传）
function Remove-Download([string]$Dir) {
  if (Test-Path -LiteralPath $Dir) { Remove-Item -LiteralPath $Dir -Recurse -Force -ErrorAction SilentlyContinue }
}
# 装好后在程序文件夹记下安装包的 SHA-256：再运行时版本没变就不用再下载、解压（-Repair 强制重装）
function Test-Installed([string]$Dir, [string]$Sha256, [string]$Exe) {
  $stamp = Join-Path $Dir '.installed'
  (Test-Path -LiteralPath (Join-Path $Dir $Exe)) -and (Test-Path -LiteralPath $stamp) -and
    ((Get-Content -LiteralPath $stamp -TotalCount 1) -eq $Sha256)
}
function Save-Installed([string]$Dir, [string]$Sha256) {
  Set-Content -LiteralPath (Join-Path $Dir '.installed') -Value $Sha256 -Encoding ASCII
}
# 旧版本的 PyInstaller 运行库（_internal、_runtime-x.y）整个删掉再解压：不留下新版已经不用的文件
function Clear-OldRuntime([string]$Dir) {
  Get-ChildItem -LiteralPath $Dir -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match '^(_internal|_runtime-[0-9.]+)$' } |
    ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force }
}
# 快捷方式用 Unicode 版 IShellLinkW：WScript.Shell 走系统 ANSI 代码页，非中文 Windows 上存不了中文名。
# DfyFile：NTFS 硬链接（同一份模型给两个程序用）与“是不是同一个文件”判断。
Add-Type -TypeDefinition @"
using System; using System.IO; using System.Runtime.InteropServices; using System.Text;
using Microsoft.Win32.SafeHandles;
[ComImport, Guid("00021401-0000-0000-C000-000000000046")] class DfyCShellLink { }
[ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("000214F9-0000-0000-C000-000000000046")]
interface IDfyShellLinkW {
  void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder f, int c, IntPtr d, uint fl);
  void GetIDList(out IntPtr p); void SetIDList(IntPtr p);
  void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int c);
  void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s);
  void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int c);
  void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s);
  void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int c);
  void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s);
  void GetHotkey(out short h); void SetHotkey(short h);
  void GetShowCmd(out int c); void SetShowCmd(int c);
  void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int c, out int i);
  void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int i);
  void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s, uint r);
  void Resolve(IntPtr h, uint f);
  void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
}
[ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("0000010b-0000-0000-C000-000000000046")]
interface IDfyPersistFile {
  void GetClassID(out Guid g); [PreserveSig] int IsDirty();
  void Load([MarshalAs(UnmanagedType.LPWStr)] string f, uint m);
  void Save([MarshalAs(UnmanagedType.LPWStr)] string f, bool r);
  void SaveCompleted([MarshalAs(UnmanagedType.LPWStr)] string f);
  void GetCurFile([MarshalAs(UnmanagedType.LPWStr)] out string f);
}
public static class DfyLnk {
  public static void Make(string lnk, string target, string wd, string icon, string arguments) {
    var l = (IDfyShellLinkW)new DfyCShellLink();
    l.SetPath(target); l.SetWorkingDirectory(wd);
    if (!String.IsNullOrEmpty(arguments)) l.SetArguments(arguments);
    if (!String.IsNullOrEmpty(icon)) l.SetIconLocation(icon, 0);
    ((IDfyPersistFile)l).Save(lnk, true);
  }
}
public static class DfyFile {
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  static extern bool CreateHardLinkW(string link, string existing, IntPtr security);
  [StructLayout(LayoutKind.Sequential)]
  struct Info { public uint Attributes, C0, C1, A0, A1, W0, W1, Volume, SizeHigh, SizeLow, Links, IndexHigh, IndexLow; }
  [DllImport("kernel32.dll", SetLastError = true)]
  static extern bool GetFileInformationByHandle(SafeFileHandle handle, out Info info);
  public static bool HardLink(string link, string existing) { return CreateHardLinkW(link, existing, IntPtr.Zero); }
  static string Id(string path) {
    using (var f = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete)) {
      Info i;
      return GetFileInformationByHandle(f.SafeFileHandle, out i) ? i.Volume + ":" + i.IndexHigh + ":" + i.IndexLow : null;
    }
  }
  public static bool SameFile(string a, string b) {
    try { string x = Id(a); return x != null && x == Id(b); }
    catch (IOException) { return false; } catch (UnauthorizedAccessException) { return false; }
  }
}
"@
function Shortcut([string]$Title, [string]$Target, [string]$Icon, [string]$Arguments = '') {
  $dirs = @([Environment]::GetFolderPath('Desktop'), (Join-Path ([Environment]::GetFolderPath('Programs')) 'DFY'))
  foreach ($d in $dirs) {
    if (-not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
    $wd = if (Test-Path -LiteralPath $Target -PathType Container) { $Target } else { Split-Path $Target }
    [DfyLnk]::Make((Join-Path $d "$Title.lnk"), $Target, $wd, $Icon, $Arguments)
  }
}
function Fail($err, [string]$Owner, [string]$Repo) {
  Say ''
  Say "部署失败 / Install failed: $($err.Exception.Message)" 'Red'
  Say '常见原因：网络断了（再双击一次会续传）、杀毒软件拦截、磁盘满了。 / Network, antivirus or disk full: just run it again, downloads resume.' 'Yellow'
  Say "还不行就截图这个窗口，到 https://github.com/$Owner/$Repo/issues 提问。" 'Yellow'
  exit 1
}
# <<< dfy-install-common

function Unzip([string]$Zip, [string]$To) {
  Say "  解压 $(Split-Path $Zip -Leaf)"
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  $z = [IO.Compression.ZipFile]::OpenRead($Zip)
  try {
    foreach ($e in $z.Entries) {
      $p = Join-Path $To $e.FullName
      if ($e.FullName.EndsWith('/')) { New-Item -ItemType Directory -Force -Path $p | Out-Null; continue }
      $d = Split-Path $p; if (-not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
      [IO.Compression.ZipFileExtensions]::ExtractToFile($e, $p, $true)
    }
  } finally { $z.Dispose() }
}

# 清掉旧版本：其它 desktop\v* 版本、没装完的 _setup-*，以及 v1.0/v1.1 的嵌入式 Python 布局（约 280 MB）。
# “输出”和运行日志不动；删不掉的（文件被占用）留到下次。
function Remove-OldVersion([string]$Keep) {
  $desktop = Join-Path $Dest 'desktop'
  if (Test-Path -LiteralPath $desktop) {
    Get-ChildItem -LiteralPath $desktop -Directory | Where-Object { $_.Name -ne $Keep } |
      ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }
  }
  Get-ChildItem -LiteralPath $Dest -Directory -Filter '_setup-*' -ErrorAction SilentlyContinue |
    ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }
  # v1.0 把 Python 解压在 runtime\python\python.exe（还没首次运行时只有 runtime.zip）
  $legacy = (Test-Path -LiteralPath (Join-Path $Dest 'app\necessity')) -and (
            (Test-Path -LiteralPath (Join-Path $Dest 'runtime\python\python.exe')) -or
            (Test-Path -LiteralPath (Join-Path $Dest 'runtime\python.exe')) -or
            (Test-Path -LiteralPath (Join-Path $Dest 'runtime.zip')))
  if ($legacy) {
    foreach ($item in 'runtime', 'runtime.zip', 'app', 'models', 'tools', '启动 存在必要性.bat',
                      'requirements.txt', 'README.md', 'LICENSE.txt', 'THIRD_PARTY_NOTICES.md') {
      $p = Join-Path $Dest $item
      if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction SilentlyContinue }
    }
    Say '  已删除旧版（嵌入式 Python）文件' 'DarkGray'
  }
}

try {
  Say "== $Name 一键部署 / one-click install ==" 'Green'
  Say "安装位置 / Install to: $Dest"
  New-Item -ItemType Directory -Force -Path $Dest | Out-Null
  $app = Join-Path $Dest "desktop\$Tag"
  $dl = Join-Path $Dest '_download'
  if (-not $Repair -and (Test-Installed $app $ArchiveSHA256 'Fornax.exe')) {
    Say "  $Tag 已安装，跳过下载（加 -Repair 强制重装）" 'DarkGray'
  } else {
    Assert-NotRunning 'Fornax' $Dest
    $drive = (Get-Item -LiteralPath $Dest).PSDrive
    $free = [math]::Round((Get-PSDrive $drive.Name).Free / 1GB, 1)
    if ($free -lt $NeedGB) { throw "磁盘空间不够：需要约 $NeedGB GB，现在只剩 $free GB。" }
    $archive = Join-Path $PSScriptRoot 'Fornax-win64.zip'        # 离线安装：压缩包放在脚本旁边
    if (Test-Path -LiteralPath $archive -PathType Leaf) {
      if ((Get-Sha256 $archive) -ne $ArchiveSHA256) { throw "本地压缩包不匹配 / Wrong ZIP for ${Tag}: $archive" }
    } else {
      $archive = Join-Path $dl "Fornax-$Tag-win64.zip"
      Fetch "$Base/Fornax-win64.zip" $archive $ArchiveSHA256
    }
    # 先解压到临时目录，完整了再换上去：中途失败不会留下半个程序
    # 临时目录名尽量短：_internal 里最深的文件约 90 个字符，整条路径要留在 Windows 的 260 字符限制以内
    $stage = Join-Path $Dest ('_setup-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
    Unzip $archive $stage
    if (-not (Test-Path -LiteralPath (Join-Path $stage 'Fornax.exe'))) { throw '安装包里没有 Fornax.exe / Fornax.exe missing' }
    if (Test-Path -LiteralPath $app) { Remove-Item -LiteralPath $app -Recurse -Force }
    New-Item -ItemType Directory -Force -Path (Split-Path $app) | Out-Null
    [IO.Directory]::Move($stage, $app)
    Save-Installed $app $ArchiveSHA256
  }
  Remove-Download $dl
  Remove-OldVersion $Tag
  $launch = Join-Path $app 'Fornax.exe'
  $out = Join-Path $Dest '输出'
  New-Item -ItemType Directory -Force -Path $out | Out-Null
  $arguments = '--output "' + $out + '"'
  if (-not $NoShortcuts) {
    Shortcut $Name $launch $launch $arguments
    Shortcut "$Name 输出" $out ''
  }
  Say "已安装 / Installed: $launch" 'Green'
  if (-not $NoLaunch) { Start-Process -FilePath $launch -ArgumentList $arguments -WorkingDirectory $app }
  exit 0
} catch { Fail $_ $Owner $Repo }
