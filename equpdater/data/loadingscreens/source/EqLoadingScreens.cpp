// EqLoadingScreens: random native 16:9 loading backgrounds for the WoW 1.12.1 client (build 5875), part of the EqShaders overhaul.
//
// How the client draws a loading screen (LoadingScreen.cpp, found by disassembly of this WoW.exe; addresses below):
//   0x406cd0  draws the background: the taxi map tiles if there are any, else 0x406cf0
//   0x406cf0  the background quad: loads the texture on first use (0x406e20 -> 0x449d90 with the path from LoadingScreens.dbc, or the
//             fallback "Interface\Glues\loading"), then draws ONE unit quad with texture [0x882e04] and the uv array at 0x882b8c
//   0x406a60  the loading frame: sets the viewport (x0,x1,y0,y1,z0,z1 in 0..1), pillarboxed to 4:3 from the aspect at [0x832a4c]
//             (1 at 4:3, 1.333 at 16:9), draws the background, then the progress bar and the rest inside that 4:3 box
//   0x407e80  tears the loading screen down: frees the texture and clears [0x882e04]      (so every loading event loads it again)
// That 4:3 viewport is the black pillarbox. The art is one texture over a unit quad, whatever its size.
//
// What this module changes (three call sites, each checked byte for byte before it is touched; any mismatch = nothing is patched):
//   0x406eba, 0x406ef1  `call 0x449d90` (create the background texture) -> HookTex: once per loading event pick a variant at random
//                       (never the previous one) and create OUR texture instead; if that fails, try another variant, then the original
//   0x406cdc            `call 0x406cf0` (draw the background)           -> HookBg: when our texture is the background, draw it with the
//                       viewport set to the whole screen (the 16:9 art + fills are baked into one 32:9 texture, uv centre-cropped to the
//                       screen's aspect), then put the 4:3 viewport back, so the bar, text and logos are drawn exactly as before
// The world's screens (IsWorldScreen) get the season's pictures. An instance, raid, battleground or event map gets its own wide
// picture when locations.txt names one and the archives hold it, and keeps the client's otherwise.
// A screen that stays the client's gets coloured sides instead of black ones: its side fill (a texture of colour ramps only, from
// that screen's edge colours, listed in fills.txt) is drawn over the whole screen, then the client's picture in its 4:3 box.
// Everything else is the client's own code. Failure of any kind = the original loading screen.
//
// Config: <game>\EqLoadingScreens\loading_screens.ini (re-read at every loading event)
//         Assets: our patch archive, Interface\Glues\LoadingScreens\EqLoadingScreens\<n>[_g].blp and fill_<screen>[_g].blp (the client
//                 reads textures from MPQs, not loose files), and loc<n>.blp, the locations' pictures
//         Log (if log=1): <game>\Logs\EqLoadingScreens.log

#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <atomic>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#include <string>

#include "EqLoadingScreensMVP.h"

namespace
{
    // WoW.exe 1.12.1.5875 (image base 0x400000, no relocation)
    constexpr uintptr_t kCallBg = 0x406cdc;       // call kFnBg
    constexpr uintptr_t kCallTexDbc = 0x406eba;   // call kFnTexCreate (path from the DBC)
    constexpr uintptr_t kCallTexFall = 0x406ef1;  // call kFnTexCreate ("Interface\Glues\loading")
    constexpr uintptr_t kFnBg = 0x406cf0;
    constexpr uintptr_t kFnLoadTex = 0x406e20;
    constexpr uintptr_t kFnTexCreate = 0x449d90;
    constexpr uintptr_t kFnSetViewport = 0x58af60;
    constexpr uintptr_t kFnTexRelease = 0x41aed0;       // fastcall(ecx = texture): what the teardown at 0x407e80 frees textures with
    constexpr uintptr_t kCallFileExists = 0x406e8c;     // call kFnFileExists (is the DBC's picture in the archives?)
    constexpr uintptr_t kFnFileExists = 0x6548b0;       // kFnTexCreate gives a missing file a placeholder, not null: ask this first
    constexpr uintptr_t kCallDrawText = 0x406e18;       // call kFnDrawText
    constexpr uintptr_t kFnDrawText = 0x5c1ef0;
    constexpr uintptr_t kVarText = 0x882e14;            // the text batch kFnBg draws after the picture (a battleground's story); null is skipped
    constexpr uintptr_t kFnSetRenderState = 0x589e60;   // fastcall(ecx = state, edx = value); the loading frame uses it for states 0xe, 0xf and 7
    constexpr int kRsBlend = 7;                          // the progress bar sets it to 2 (alpha) at 0x4071b1
    constexpr int kBlendOpaque = 0;    constexpr uintptr_t kVarTexture = 0x882e04;
    constexpr uintptr_t kVarLoadId = 0x82f00c;
    constexpr uintptr_t kVarAspect = 0x832a4c;
    constexpr uintptr_t kUv = 0x882b8c;           // 4 vertices x (u, v), shared with the progress bar's quads: restored after every use

    constexpr float kCompositeAspect = 32.0f / 9.0f;   // what tools\build_loading_assets.py bakes
    constexpr float kArtAspect = 16.0f / 9.0f;
    constexpr float kClientAspect = 4.0f / 3.0f;       // the box the client draws its own screens in

    using TexCreate_t = void*(__fastcall*)(const char* path, void* st, int a, int b, int c);   // ecx, edx, 3 on the stack, callee cleans
    using SetViewport_t = void(__stdcall*)(float, float, float, float, float, float);
    using Bg_t = char(__cdecl*)();
    using SetRenderState_t = void(__fastcall*)(int state, int value);
    using TexRelease_t = void(__fastcall*)(void* texture);
    using FileExists_t = int(__stdcall*)(const char* path);
    using DrawText_t = void(__fastcall*)(uint32_t batch);

    EqLoadingScreens::MVP g_mvp;
    std::string g_gameDir;
    FILE* g_log = nullptr;
    bool g_logOn = false;
    bool g_ready = false;
    std::atomic<bool> g_active{false};     // our texture is the current background
    std::atomic<bool> g_eventOpen{false};
    std::atomic<DWORD> g_eventStart{0};
    std::set<std::string> g_fills;         // screen names with a side fill (fills.txt)
    std::map<std::string, std::string> g_locations;   // screen name -> its wide picture's texture (locations.txt)
    void* g_fill = nullptr;                // the side fill of the client screen now loading; released at the next one
    HWND g_hwnd = nullptr;
    int g_lastW = 0, g_lastH = 0;

    void Log(const char* fmt, ...)
    {
        if (!g_logOn) return;
        if (!g_log)
        {
            const std::string path = g_gameDir + "Logs\\EqLoadingScreens.log";
            g_log = fopen(path.c_str(), "w");
            if (!g_log) { g_logOn = false; return; }
        }
        fputs("[EqLoadingScreens] ", g_log);
        va_list a; va_start(a, fmt); vfprintf(g_log, fmt, a); va_end(a);
        fputc('\n', g_log); fflush(g_log);
    }

    bool FileExists(const std::string& p) { const DWORD a = GetFileAttributesA(p.c_str()); return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY); }

    // the game window's client size = the back buffer
    bool ScreenSize(int& w, int& h)
    {
        if (!g_hwnd || !IsWindow(g_hwnd))
        {
            g_hwnd = FindWindowA("GxWindowClassD3d", nullptr);
            if (!g_hwnd) g_hwnd = FindWindowA(nullptr, "World of Warcraft");
        }
        RECT r{};
        if (g_hwnd && GetClientRect(g_hwnd, &r) && r.right > 0 && r.bottom > 0) { g_lastW = r.right; g_lastH = r.bottom; }
        w = g_lastW; h = g_lastH;
        return w > 0 && h > 0;
    }

    std::string TexPath(const std::string& stem, bool gradient)
    {
        return "Interface\\Glues\\LoadingScreens\\EqLoadingScreens\\" + stem + (gradient ? "_g" : "") + ".blp";
    }
    std::string Stem(const std::string& filename) { return filename.substr(0, filename.rfind('.')); }
    std::string Hex(const EqLoadingScreens::Colour& c) { char b[16]; snprintf(b, sizeof b, "#%02X%02X%02X", c.r, c.g, c.b); return b; }

    void LogEvent(const EqLoadingScreens::Variant& v, int w, int h)
    {
        Log("Begin loading event");
        Log("Variant: %s", v.filename.c_str());
        Log("Backbuffer: %dx%d (aspect %.3f)", w, h, h ? (float)w / h : 0.0f);
        Log("Target aspect: 16:9");
        if (w > 0 && h > 0)
        {
            const float aspect = (float)w / h;
            if (aspect >= kArtAspect)
            {
                const float artW = h * kArtAspect, x0 = (w - artW) * 0.5f;
                Log("Art rect: x=%.0f -> %.0f of %d (fill %s: left %.0f px, right %.0f px)", x0, x0 + artW, w, g_mvp.GetSettings().gradient ? "gradient" : "solid", x0, x0);
                if (x0 > 0.5f) { Log("Left fill: %s", Hex(v.leftFill).c_str()); Log("Right fill: %s", Hex(v.rightFill).c_str()); }
            }
            else
                Log("Narrower than 16:9: centre-cover crop, %.1f%% of the art's width shown", 100.0f * aspect / kArtAspect);
        }
    }

    // ---- the client's own screen, with coloured sides when we have them for it ----------------------------------------------------
    void* Keep(const char* path, void* st, int a, int b, int c)
    {
        const TexCreate_t orig = reinterpret_cast<TexCreate_t>(kFnTexCreate);
        g_active = false;                      // the client's own quad and uv, not our full-width one
        void* tex = orig(path, st, a, b, c);
        const std::string name = EqLoadingScreens::ScreenName(path);
        if (tex && g_fills.count(name))
            g_fill = orig(TexPath("fill_" + name, g_mvp.GetSettings().gradient).c_str(), st, a, b, c);
        Log("Keeping the client's screen: %s (%s sides)", path ? path : "(none)", g_fill ? "coloured" : "black");
        return tex;
    }

    // the wide picture of the location this screen belongs to; null when it has none
    void* LocationPicture(const char* path, void* st, int a, int b, int c)
    {
        const auto found = g_locations.find(EqLoadingScreens::ScreenName(path));
        if (found == g_locations.end()) return nullptr;
        const std::string tp = TexPath(found->second, false);
        void* tex = nullptr;
        if (reinterpret_cast<FileExists_t>(kFnFileExists)(tp.c_str()))
            tex = reinterpret_cast<TexCreate_t>(kFnTexCreate)(tp.c_str(), st, a, b, c);
        Log("Location picture for %s: %s%s", path, tp.c_str(), tex ? "" : " (not available)");
        if (tex) { g_active = true; g_eventOpen = true; g_eventStart = GetTickCount(); }
        return tex;
    }

    // ---- the texture hook --------------------------------------------------------------------------------------------------------
    void* __fastcall HookTex(const char* path, void* st, int a, int b, int c)
    {
        const TexCreate_t orig = reinterpret_cast<TexCreate_t>(kFnTexCreate);
        if (!g_ready) return orig(path, st, a, b, c);
        if (g_fill) { reinterpret_cast<TexRelease_t>(kFnTexRelease)(g_fill); g_fill = nullptr; }

        g_mvp.ReloadSettings(g_gameDir + "EqLoadingScreens\\loading_screens.ini");   // ultrawide_fill, log, debug: edits apply at the next load
        g_logOn = g_mvp.GetSettings().log;
        if (!g_mvp.GetSettings().enabled) { g_active = false; return orig(path, st, a, b, c); }
        if (!EqLoadingScreens::IsWorldScreen(path))
        {
            void* tex = LocationPicture(path, st, a, b, c);
            return tex ? tex : Keep(path, st, a, b, c);
        }
        int w = 0, h = 0;
        ScreenSize(w, h);
        if (!g_mvp.BeginLoadingEvent(static_cast<uint32_t>(w), static_cast<uint32_t>(h)))
        {
            Log("No valid custom backgrounds available");
            return Keep(path, st, a, b, c);
        }
        g_eventOpen = true;
        g_eventStart = GetTickCount();
        const bool wantGradient = g_mvp.GetSettings().gradient;
        do
        {
            const EqLoadingScreens::Variant* v = g_mvp.CurrentVariant();
            if (!v) break;
            const std::string stem = Stem(v->filename);
            for (int pass = 0; pass < 2; ++pass)
            {
                const bool gradient = wantGradient && pass == 0;
                if (pass == 1 && !wantGradient) break;
                const std::string tp = TexPath(stem, gradient);
                void* tex = orig(tp.c_str(), st, a, b, c);
                if (tex)
                {
                    g_active = true;
                    LogEvent(*v, w, h);
                    if (gradient != wantGradient) Log("Gradient texture missing for %s, using the solid one", v->filename.c_str());
                    return tex;
                }
                Log("Failed to create texture for %s", tp.c_str());
            }
            Log("Trying another variant");
        } while (g_mvp.RetryNext());

        Log("No valid custom backgrounds available");
        return Keep(path, st, a, b, c);
    }

    // ---- drawing -----------------------------------------------------------------------------------------------------------------
    // kFnBg's picture, whatever is in kVarTexture, over the whole screen: a 32:9 texture, centre-cropped to the screen's aspect;
    // without the text, which belongs in the client's 4:3 box
    void DrawWide(float screen, int dbg)
    {
        const float fit = screen / kCompositeAspect;
        const float vis = dbg == 2 ? 1.0f : (fit < 1.0f ? fit : 1.0f);   // share of the 32:9 texture that fits the screen
        const float u0 = (1.0f - vis) * 0.5f, u1 = 1.0f - u0;

        float* uv = reinterpret_cast<float*>(kUv);
        float saved[8];
        memcpy(saved, uv, sizeof saved);
        const SetViewport_t setvp = reinterpret_cast<SetViewport_t>(kFnSetViewport);
        if (dbg != 1)
        {
            uv[0] = u0; uv[1] = 1.0f; uv[2] = u1; uv[3] = 1.0f; uv[4] = u0; uv[5] = 0.0f; uv[6] = u1; uv[7] = 0.0f;   // the client's own v order
            setvp(0.0f, 1.0f, 0.0f, 1.0f, 0.0f, 1.0f);              // the whole screen: no pillarbox for the background
        }
        // the client never sets a blend mode for the background (the bar sets its own, 2, later): it inherits the last frame's, and a
        // blending mode lets the previous scene show through the art
        const SetRenderState_t setrs = reinterpret_cast<SetRenderState_t>(kFnSetRenderState);
        setrs(kRsBlend, kBlendOpaque);
        volatile uint32_t* text = reinterpret_cast<volatile uint32_t*>(kVarText);
        const uint32_t batch = *text;
        *text = 0;
        reinterpret_cast<Bg_t>(kFnBg)();
        *text = batch;
        if (dbg != 1)
        {
            // back to the 4:3 viewport the client chose for the rest of the loading screen (the same maths as 0x406a60)
            const float v = *reinterpret_cast<volatile float*>(kVarAspect);
            float A = 1.0f, B = 0.0f, C = 0.0f, D = 1.0f;
            if (v > 1.0f) { D = 1.0f / v; B = (1.0f - D) * 0.5f; }
            else if (v < 1.0f) { A = v; C = (1.0f - A) * 0.5f; }
            setvp(B, D + B, C, A + C, 0.0f, 1.0f);
        }
        memcpy(uv, saved, sizeof saved);
    }

    // the side fill under a client screen: the same draw with the fill in the picture's place
    void DrawFill(float screen)
    {
        volatile uint32_t* texture = reinterpret_cast<volatile uint32_t*>(kVarTexture);
        const uint32_t art = *texture;
        if (!art) return;
        *texture = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(g_fill));
        DrawWide(screen, 0);
        *texture = art;
    }

    // ---- the draw hook -----------------------------------------------------------------------------------------------------------
    extern "C" void __cdecl HookBg()
    {
        const Bg_t bg = reinterpret_cast<Bg_t>(kFnBg);
        if (!g_ready) { bg(); return; }

        // make the texture exist first, so we know whose art it is before choosing a viewport (what kFnBg would do itself)
        if (*reinterpret_cast<volatile uint32_t*>(kVarTexture) == 0 && *reinterpret_cast<volatile int32_t*>(kVarLoadId) != -1)
            reinterpret_cast<Bg_t>(kFnLoadTex)();
        int w = 0, h = 0;
        ScreenSize(w, h);
        const float screen = (w > 0 && h > 0) ? (float)w / h : kArtAspect;
        if (!g_active)
        {
            if (g_fill && screen > kClientAspect + 0.01f) DrawFill(screen);
            bg();
            return;
        }
        DrawWide(screen, g_mvp.GetSettings().debug);                  // developer switch, 0 in normal use
        reinterpret_cast<DrawText_t>(kFnDrawText)(*reinterpret_cast<volatile uint32_t*>(kVarText));
    }

    // ---- loading-event end: the client frees the texture and clears the handle ------------------------------------------------------
    DWORD WINAPI Watcher(LPVOID)
    {
        int idle = 0;
        for (;;)
        {
            Sleep(150);
            if (!g_eventOpen) { idle = 0; continue; }
            const bool gone = *reinterpret_cast<volatile uint32_t*>(kVarTexture) == 0;
            idle = gone && GetTickCount() - g_eventStart > 700 ? idle + 1 : 0;
            if (idle >= 3)                                          // gone for ~450 ms, so not the gap before the handle is stored
            {
                Log("End loading event");
                g_eventOpen = false; g_active = false; idle = 0;
                g_mvp.EndLoadingEvent();
            }
        }
    }

    // a `call rel32` at `site` that goes to `expectedTarget`
    bool CheckCall(uintptr_t site, uintptr_t expectedTarget, const char* what)
    {
        const uint8_t* p = reinterpret_cast<const uint8_t*>(site);
        if (IsBadReadPtr(p, 5) || p[0] != 0xE8) { Log("patch %s: no call at 0x%08X", what, (unsigned)site); return false; }
        const int32_t rel = *reinterpret_cast<const int32_t*>(p + 1);
        if (static_cast<uintptr_t>(site + 5 + rel) != expectedTarget) { Log("patch %s: call at 0x%08X goes elsewhere (another client build?)", what, (unsigned)site); return false; }
        return true;
    }

    bool PatchCall(uintptr_t site, void* hook)
    {
        uint8_t* p = reinterpret_cast<uint8_t*>(site);
        DWORD old = 0;
        if (!VirtualProtect(p, 5, PAGE_EXECUTE_READWRITE, &old)) return false;
        *reinterpret_cast<int32_t*>(p + 1) = static_cast<int32_t>(reinterpret_cast<uintptr_t>(hook) - (site + 5));
        VirtualProtect(p, 5, old, &old);
        FlushInstructionCache(GetCurrentProcess(), p, 5);
        return true;
    }

    void Init(HMODULE self)
    {
        char buf[MAX_PATH] = {};
        GetModuleFileNameA(self, buf, MAX_PATH);
        g_gameDir = buf;
        g_gameDir = g_gameDir.substr(0, g_gameDir.find_last_of("\\/") + 1);
        // VanillaFixes loads dlls from the game folder; if this one sits elsewhere use the exe's folder
        if (!FileExists(g_gameDir + "WoW.exe"))
        {
            GetModuleFileNameA(nullptr, buf, MAX_PATH);
            g_gameDir = buf; g_gameDir = g_gameDir.substr(0, g_gameDir.find_last_of("\\/") + 1);
        }

        const std::string ini = g_gameDir + "EqLoadingScreens\\loading_screens.ini";
        g_mvp.LoadIni(ini);
        if (!FileExists(ini)) { return; }                  // no config: nothing to do, nothing logged
        g_logOn = g_mvp.GetSettings().log;
        if (!g_mvp.GetSettings().enabled) { Log("Disabled in loading_screens.ini"); return; }
        if (reinterpret_cast<uintptr_t>(GetModuleHandleA(nullptr)) != 0x400000) { Log("WoW.exe is not at 0x400000: not patching"); return; }

        // the pool: the variants the installer converted (runtime_assets.txt), else whatever .blp files are on disk
        const std::string dir = g_gameDir + "Interface\\Glues\\LoadingScreens\\EqLoadingScreens\\";
        std::set<std::string> listed;
        bool haveList = false;
        {
            std::ifstream f(g_gameDir + "EqLoadingScreens\\runtime_assets.txt");
            std::string line;
            while (f && std::getline(f, line))
            {
                while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
                if (!line.empty()) { listed.insert(line); haveList = true; }
            }
        }
        {
            std::ifstream f(g_gameDir + "EqLoadingScreens\\fills.txt");
            std::string line;
            while (f && std::getline(f, line))
            {
                while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
                if (!line.empty()) g_fills.insert(line);
            }
        }
        {
            std::ifstream f(g_gameDir + "EqLoadingScreens\\locations.txt");   // "<screen name> <texture>" a line
            std::string line, screen, picture;
            while (std::getline(f, line))
                if (std::istringstream(line) >> screen >> picture) g_locations[screen] = picture;
        }
        const size_t before = g_mvp.VariantCount();
        // the list = what the installer packed into patch-L.mpq; without a list, loose files on disk
        const size_t left = g_mvp.Filter([&](const std::string& stem) { return haveList ? listed.count(stem) != 0 : FileExists(dir + stem + ".blp"); });
        Log("Variants in the config: %u, with converted textures: %u (%s fill)", (unsigned)before, (unsigned)left, g_mvp.GetSettings().gradient ? "gradient" : "solid");
        Log("Client screens with coloured sides: %u", (unsigned)g_fills.size());
        Log("Client screens with a picture of their own: %u", (unsigned)g_locations.size());
        if (!left && g_fills.empty() && g_locations.empty()) { Log("No valid custom backgrounds available"); Log("Restoring original loading renderer"); return; }

        // every site is checked before any is touched: a partial patch would be worse than none
        if (!CheckCall(kCallTexDbc, kFnTexCreate, "texture (DBC path)") || !CheckCall(kCallTexFall, kFnTexCreate, "texture (fallback)") ||
            !CheckCall(kCallBg, kFnBg, "background draw") || !CheckCall(kCallFileExists, kFnFileExists, "file check") ||
            !CheckCall(kCallDrawText, kFnDrawText, "text draw"))
        {
            Log("A call site did not match: the original loading renderer stays");
            return;
        }
        PatchCall(kCallTexDbc, reinterpret_cast<void*>(&HookTex));
        PatchCall(kCallTexFall, reinterpret_cast<void*>(&HookTex));
        PatchCall(kCallBg, reinterpret_cast<void*>(&HookBg));
        g_ready = true;
        Log("Hooks installed");
        CreateThread(nullptr, 0, Watcher, nullptr, 0, nullptr);
    }
}

BOOL WINAPI DllMain(HINSTANCE inst, DWORD reason, LPVOID)
{
    if (reason == DLL_PROCESS_ATTACH)
    {
        DisableThreadLibraryCalls(inst);
        Init(inst);
    }
    return TRUE;
}
