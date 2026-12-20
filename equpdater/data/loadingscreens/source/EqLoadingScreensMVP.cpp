#include "EqLoadingScreensMVP.h"
#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <fstream>
#include <random>
#include <sstream>

namespace EqLoadingScreens {

static bool HexColour(const std::string& s, Colour& out) {
    if (s.size() != 6) return false;
    auto hex = [](char c)->int {
        if (c >= '0' && c <= '9') return c-'0';
        c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
        if (c >= 'A' && c <= 'F') return 10 + (c-'A');
        return -1;
    };
    int v[6];
    for (int i=0;i<6;i++) if ((v[i]=hex(s[i])) < 0) return false;
    out.r = static_cast<std::uint8_t>((v[0]<<4)|v[1]);
    out.g = static_cast<std::uint8_t>((v[2]<<4)|v[3]);
    out.b = static_cast<std::uint8_t>((v[4]<<4)|v[5]);
    out.a = 255;
    return true;
}

bool MVP::LoadIni(const std::string& path) {
    std::ifstream f(path);
    if (!f) return false;

    variants_.clear();
    settings_ = Settings{};
    std::string line, section;
    auto trim = [](std::string s) {
        const char* ws = " \t\r\n";
        s.erase(0, s.find_first_not_of(ws)); s.erase(s.find_last_not_of(ws) + 1); return s;
    };
    while (std::getline(f, line)) {
        line = trim(line.substr(0, line.find(';')));
        if (line.empty()) continue;
        if (line[0] == '[') { section = line; continue; }
        if (section == "[general]") {
            const auto eq = line.find('=');
            if (eq == std::string::npos) continue;
            std::string k = trim(line.substr(0, eq)), v = trim(line.substr(eq + 1));
            for (auto& ch : k) ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
            for (auto& ch : v) ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
            if (k == "enabled") settings_.enabled = v != "0";
            else if (k == "log") settings_.log = v == "1";
            else if (k == "ultrawide_fill") settings_.gradient = v == "gradient";
            else if (k == "avoid_immediate_repeat") settings_.avoidRepeat = v != "0";
            else if (k == "debug") settings_.debug = std::atoi(v.c_str());
            continue;
        }
        if (line.rfind("variant=", 0) != 0) continue;
        std::stringstream ss(line.substr(8));
        std::string file, left, right;
        if (!std::getline(ss,file,',')) continue;
        if (!std::getline(ss,left,',')) continue;
        if (!std::getline(ss,right,',')) continue;
        Variant v;
        v.filename = file;
        if (!HexColour(left,v.leftFill) || !HexColour(right,v.rightFill)) continue;
        variants_.push_back(v);
    }
    current_ = previous_ = -1;
    failed_.assign(variants_.size(), 0);
    return !variants_.empty();
}

int MVP::PickVariantIndex() {
    if (variants_.empty()) return -1;
    if (variants_.size() == 1) return 0;

    static std::mt19937 rng{std::random_device{}()};
    std::uniform_int_distribution<int> dist(0, static_cast<int>(variants_.size())-1);
    int pick;
    do { pick = dist(rng); } while (settings_.avoidRepeat && pick == previous_);
    return pick;
}

Layout MVP::ComputeLayout(std::uint32_t w, std::uint32_t h) const {
    Layout out{};
    if (!w || !h) return out;

    constexpr float target = 16.0f / 9.0f;
    const float screen = static_cast<float>(w) / static_cast<float>(h);

    if (screen >= target) {
        out.artHeight = static_cast<float>(h);
        out.artWidth  = out.artHeight * target;
        out.artX = (static_cast<float>(w) - out.artWidth) * 0.5f;
        out.artY = 0.0f;
        out.hasLeftFill  = out.artX > 0.5f;
        out.hasRightFill = out.artX > 0.5f;
    } else {
        // Cover crop for <16:9. Preserve aspect ratio, crop horizontally.
        out.artWidth = static_cast<float>(w);
        out.artHeight = static_cast<float>(h);
        const float visibleFraction = screen / target;
        const float crop = (1.0f - visibleFraction) * 0.5f;
        out.u0 = crop;
        out.u1 = 1.0f - crop;
    }
    return out;
}

bool MVP::BeginLoadingEvent(std::uint32_t screenWidth, std::uint32_t screenHeight) {
    failed_.assign(variants_.size(), 0);
    int pick = PickVariantIndex();
    if (pick < 0) return false;
    current_ = pick;
    previous_ = pick;
    layout_ = ComputeLayout(screenWidth, screenHeight);
    return true;
}

bool MVP::RetryNext() {
    if (current_ < 0) return false;
    failed_[current_] = 1;
    std::vector<int> left;
    for (size_t i = 0; i < variants_.size(); ++i) if (!failed_[i]) left.push_back(static_cast<int>(i));
    if (left.empty()) return false;
    static std::mt19937 rng{std::random_device{}()};
    current_ = previous_ = left[std::uniform_int_distribution<size_t>(0, left.size() - 1)(rng)];
    return true;
}

void MVP::EndLoadingEvent() {
    current_ = -1;
}

const Variant* MVP::CurrentVariant() const {
    if (current_ < 0 || current_ >= static_cast<int>(variants_.size())) return nullptr;
    return &variants_[current_];
}

} // namespace EqLoadingScreens
