# What Direct3D 9 tells a 32-bit game (like WoW.exe) about each monitor: how many display modes, how many resolutions,
# and whether the ultrawide ones are there. Run it with the 32-bit PowerShell and the d3d9.dll to measure:
#   C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe -File d3d9_modes.ps1 -dll C:\Windows\SysWOW64\d3d9.dll
#   ... -dll D:\Game\d3d9.dll        (a DXVK build)
#   ... -dll D:\Game\d3d9.dll        (a DXVK build)
# Read only: it creates a Direct3D 9 object, asks, and exits. See docs/v3/ULTRAWIDE.md.
param([string]$dll)
Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices; using System.Collections.Generic;
public class D {
  [DllImport("kernel32.dll", CharSet=CharSet.Unicode)] static extern IntPtr LoadLibraryW(string p);
  [DllImport("kernel32.dll")] static extern IntPtr GetProcAddress(IntPtr h, string n);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate IntPtr Create(uint v);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate uint Count(IntPtr t, uint a, uint f);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int EnumM(IntPtr t, uint a, uint f, uint i, IntPtr m);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate uint AdCount(IntPtr t);
  public static string Run(string dll) {
    IntPtr h = LoadLibraryW(dll); if (h == IntPtr.Zero) return "LoadLibrary failed " + Marshal.GetLastWin32Error() + " (bitness " + (IntPtr.Size * 8) + ")";
    var create = (Create)Marshal.GetDelegateForFunctionPointer(GetProcAddress(h, "Direct3DCreate9"), typeof(Create));
    IntPtr d3d = create(32); IntPtr vt = Marshal.ReadIntPtr(d3d);
    var ac = (AdCount)Marshal.GetDelegateForFunctionPointer(Marshal.ReadIntPtr(vt, 4 * IntPtr.Size), typeof(AdCount));
    var cnt = (Count)Marshal.GetDelegateForFunctionPointer(Marshal.ReadIntPtr(vt, 6 * IntPtr.Size), typeof(Count));
    var en = (EnumM)Marshal.GetDelegateForFunctionPointer(Marshal.ReadIntPtr(vt, 7 * IntPtr.Size), typeof(EnumM));
    string o = "bitness " + (IntPtr.Size * 8) + "; adapters " + ac(d3d) + "\n";
    IntPtr buf = Marshal.AllocHGlobal(16);
    for (uint a = 0; a < ac(d3d); a++) {
      uint n = cnt(d3d, a, 22); var res = new List<string>(); var seen = new HashSet<string>(); int maxw = 0;
      for (uint j = 0; j < n; j++) { if (en(d3d, a, 22, j, buf) == 0) { int w = Marshal.ReadInt32(buf, 0), hh = Marshal.ReadInt32(buf, 4); string k = w + "x" + hh; if (seen.Add(k)) res.Add(k); if (w > maxw) maxw = w; } }
      o += "adapter " + a + ": " + n + " modes, " + seen.Count + " resolutions, widest " + maxw + "; has 3440x1440=" + seen.Contains("3440x1440") + " 2560x1080=" + seen.Contains("2560x1080") + " 2560x1440=" + seen.Contains("2560x1440") + "\n";
    }
    return o;
  }
}
"@
[D]::Run($dll)
