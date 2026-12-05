# Loads VanillaMultiMonitorFix.dll into this (32-bit) PowerShell and asks what the game's first EnumDisplayDevices
# question gets back, before and after. Run with C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe -File vmm_probe.ps1 -dll <game>\VanillaMultiMonitorFix.dll -dir <game>. Read only.
param([string]$dll, [string]$dir)
Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices;
public class V {
  [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern IntPtr LoadLibraryW(string p);
  [DllImport("kernel32.dll", CharSet=CharSet.Unicode)] public static extern bool SetCurrentDirectoryW(string p);
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Ansi)] public struct DD { public int cb; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string DeviceName; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string DeviceString; public int StateFlags; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string DeviceID; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string DeviceKey; }
  [DllImport("user32.dll", CharSet=CharSet.Ansi)] public static extern bool EnumDisplayDevicesA(string dev, int n, ref DD d, int f);
  public static string Ask(int n) { var d = new DD(); d.cb = Marshal.SizeOf(d); return EnumDisplayDevicesA(null, n, ref d, 0) ? d.DeviceName + " flags=" + d.StateFlags : "(none)"; }
}
"@
"bitness " + [IntPtr]::Size * 8
"before the mod : device 0 = " + [V]::Ask(0) + " | device 1 = " + [V]::Ask(1)
[V]::SetCurrentDirectoryW($dir) | Out-Null
$h = [V]::LoadLibraryW($dll); "loaded mod: " + ($h -ne [IntPtr]::Zero)
"after the mod  : device 0 = " + [V]::Ask(0) + " | device 1 = " + [V]::Ask(1) + " | device 2 = " + [V]::Ask(2)
