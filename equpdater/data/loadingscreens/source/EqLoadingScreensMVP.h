#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace EqLoadingScreens {

// The screen's name: the file name without folder or extension, in lower case.
inline std::string ScreenName(const char* path) {
    if (!path) return {};
    std::string name(path);
    name = name.substr(name.find_last_of("\\/") + 1);
    name = name.substr(0, name.rfind('.'));
    for (char& c : name) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    return name;
}

// Whether the screen the client asked for is the world's: the two continents (LoadingScreens.dbc) and the client's
// fallback for a map with none. Dungeons, raids, battlegrounds, arenas and event maps keep their own picture.
inline bool IsWorldScreen(const char* path) {
    const std::string name = ScreenName(path);
    return name == "loadscreeneasternkingdom" || name == "loadscreenkalimdor" || name == "loading";
}

struct Colour {
    std::uint8_t r{}, g{}, b{}, a{255};
};

struct Variant {
    std::string filename;
    Colour leftFill;
    Colour rightFill;
};

// [general] of loading_screens.ini
struct Settings {
    bool enabled{true};
    bool log{false};
    bool gradient{false};     // ultrawide_fill=gradient; anything else is solid
    bool avoidRepeat{true};
    int debug{0};             // developer switch: 1 = our texture in the client's own 4:3 viewport, 2 = the client's texture in the full viewport
};

struct Layout {
    float artX{};
    float artY{};
    float artWidth{};
    float artHeight{};
    float u0{0.0f}, v0{0.0f}, u1{1.0f}, v1{1.0f};
    bool hasLeftFill{};
    bool hasRightFill{};
};

class MVP {
public:
    bool LoadIni(const std::string& path);
    const Settings& GetSettings() const { return settings_; }
    size_t VariantCount() const { return variants_.size(); }
    // Keep only the variants for which keep(stem) is true (stem = filename without extension). Returns how many are left.
    template <class F> size_t Filter(F keep) {
        std::vector<Variant> out;
        for (auto& v : variants_) { auto d = v.filename.rfind('.'); if (keep(v.filename.substr(0, d))) out.push_back(v); }
        variants_.swap(out); current_ = previous_ = -1; return variants_.size();
    }
    // The picked variant's texture failed: pick another one that has not failed in this event. False when none is left.
    bool RetryNext();
    // Re-read only [general] (ultrawide_fill, log, debug...), keeping the variant pool: so edits to the ini apply at the next loading event.
    void ReloadSettings(const std::string& path) { MVP t; if (t.LoadIni(path)) settings_ = t.settings_; }
    bool BeginLoadingEvent(std::uint32_t screenWidth, std::uint32_t screenHeight);
    void EndLoadingEvent();

    const Variant* CurrentVariant() const;
    const Layout& CurrentLayout() const { return layout_; }

private:
    Layout ComputeLayout(std::uint32_t w, std::uint32_t h) const;
    int PickVariantIndex();

    std::vector<Variant> variants_;
    std::vector<char> failed_;
    Settings settings_{};
    int current_{-1};
    int previous_{-1};
    Layout layout_{};
};

} // namespace EqLoadingScreens
