// FANGCUN level forge -- an OFFLINE design aid, never shipped to players.
//
// It mirrors core/rules.py so that a design can be tried a few hundred times
// a second instead of once.  It only ever PROPOSES levels: whatever it emits
// is re-solved by the Python engine (tools/verify_library.py) before it may
// enter the library, and tools/test_forge.py replays random games through
// both engines and compares every state.  rules.py stays the arbiter.
//
//   g++ -O2 -std=c++17 -o forge forge.cpp
//   forge fuzz  <seed> <steps> < level          random game, one line a turn
//   forge solve [max_states]   < level          optimal line and metrics
//   forge grow  <seed> <seconds> <max_states> < recipe     (see recipes/)

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <map>
#include <random>
#include <sstream>
#include <string>
#include <unordered_set>
#include <vector>
using namespace std;
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
typedef pair<int, int> pair_t;

static const u8 NONE = 255;
enum { UP, DOWN, LEFT, RIGHT };
// Lanterns are missing on purpose: light changes nothing for a solver.
enum { PULL, BOMB, ANCHOR, SWAP, FAN, DYE, PATCH, GLUE, ITEMS };
static const char ITEM_CH[] = "HSAXNDKG";
enum { A_PULL = 4, A_CUT = 8, A_SWAP = 12, A_FAN = 16, A_DYE = 20, A_PATCH = 24, A_GLUE = 28, A_PIN = 32, A_TAPE = 33 };
static inline int opp(int d) { return d ^ 1; }
static inline int mir(int d) { return d >= LEFT ? d ^ 1 : d; }

struct Level {
  int W = 0, H = 0, N = 0, D[4];
  vector<u8> solid, voidc, frame, goal, redgoal, deep, ice, plate, door, pad;
  vector<u8> portal, wind, loot, spec;   // NONE = absent; spec: bit number
  vector<u8> flap;                       // flip value in which it stands
  int nspec = 0, echoLimit = 0, nplates = 0, dark = 0;
  vector<u8> goals, plates, lootCells, buttons;
};

static const int MAXB = 9, MAXR = 9, MAXQ = 5, MAXC = 3, MAXG = 2;
struct State {
  u8 player, twin, echo, anchor;
  u8 items[ITEMS], flip;
  u8 nb, nr, nq, nc, ng;
  u8 box[MAXB], red[MAXR], q[MAXQ], cut[MAXC];
  u8 glue[MAXG][2];                      // pairs of boxes, (low, high)
  uint16_t loot, blank;
  u32 pits, half, thin;
  bool operator==(const State& o) const { return !memcmp(this, &o, sizeof o); }
};
static_assert(sizeof(State) == 64, "State must have no hidden padding");

static inline u64 hashState(const State& s) {
  u64 h = 1469598103934665603ULL, w;
  const char* p = (const char*)&s;
  for (size_t i = 0; i < sizeof s; i += 8) {
    memcpy(&w, p + i, 8);
    h = (h ^ w) * 0x9E3779B97F4A7C15ULL;
    h ^= h >> 32;
  }
  return h;
}

// ------------------------------------------------------------------ rules

static inline bool hasBox(const State& s, int c) {
  for (int i = 0; i < s.nb; i++) if (s.box[i] == c) return true;
  for (int i = 0; i < s.nr; i++) if (s.red[i] == c) return true;
  return false;
}
static inline bool hasRed(const State& s, int c) {
  for (int i = 0; i < s.nr; i++) if (s.red[i] == c) return true;
  return false;
}
static void sortList(u8* a, int n) {
  for (int i = 1; i < n; i++)
    for (int j = i; j > 0 && a[j] < a[j - 1]; j--) swap(a[j], a[j - 1]);
}
// move the box at `from` to `to` (NONE = it is gone)
static void relocate(State& s, int from, int to) {
  u8* a = s.box; u8* n = &s.nb;
  if (hasRed(s, from)) { a = s.red; n = &s.nr; }
  int k = 0;
  while (a[k] != from) k++;
  if (to == NONE) { a[k] = a[*n - 1]; a[*n - 1] = 0; (*n)--; }
  else a[k] = to;
  sortList(a, *n);
}
static inline int mateOf(const State& s, int c) {
  for (int i = 0; i < s.ng; i++) {
    if (s.glue[i][0] == c) return s.glue[i][1];
    if (s.glue[i][1] == c) return s.glue[i][0];
  }
  return -1;
}
static void addGlue(State& s, int a, int b) {
  s.glue[s.ng][0] = min(a, b); s.glue[s.ng++][1] = max(a, b);
  sort((pair<u8, u8>*)s.glue, (pair<u8, u8>*)s.glue + s.ng);
}
static void dropGlue(State& s, int c) {
  for (int i = 0; i < s.ng; i++)
    if (s.glue[i][0] == c || s.glue[i][1] == c) {
      s.ng--;
      for (int j = 0; j < 2; j++) { s.glue[i][j] = s.glue[s.ng][j]; s.glue[s.ng][j] = 0; }
      sort((pair<u8, u8>*)s.glue, (pair<u8, u8>*)s.glue + s.ng);
      return;
    }
}
static inline bool doorOpen(const Level& L, const State& s) {
  if (!L.nplates) return true;
  for (u8 p : L.plates)
    if (p == s.player || p == s.twin || p == s.echo || hasBox(s, p)) return true;
  return false;
}
static inline bool isWall(const Level& L, const State& s, int c) {
  if (!L.solid[c]) return false;
  for (int i = 0; i < s.nc; i++) if (s.cut[i] == c) return false;
  return true;
}
static inline bool blocked(const Level& L, const State& s, int c) {
  if (isWall(L, s, c) || L.flap[c] == s.flip) return true;
  return L.door[c] && !doorOpen(L, s);
}
enum { B_PLAYER, B_TWIN, B_ECHO, B_BOX };
static inline u8& body(State& s, int who) {
  return who == B_PLAYER ? s.player : who == B_TWIN ? s.twin : s.echo;
}
static inline bool bodyAt(const State& s, int c, int mover) {
  return (s.player == c && mover != B_PLAYER) ||
         (s.twin == c && mover != B_TWIN) || (s.echo == c && mover != B_ECHO);
}
static int portalOut(const Level& L, const State& s, int c, int mover, int skip) {
  int d = L.portal[c];
  if (d == NONE) return c;
  if (blocked(L, s, d) || (d != skip && hasBox(s, d)) || bodyAt(s, d, mover)) return -1;
  return d;
}
static inline bool pitAt(const Level& L, const State& s, int c) {
  return L.spec[c] != NONE && (s.pits >> L.spec[c] & 1);
}
// `skip`: the moving box's own old cell.  Returns cell, -1 no move, -2 fell.
static int glide(const Level& L, State& s, int start, int dir, int mover,
                 bool momentum, int skip, bool blown = false) {
  int pos = start; bool moved = momentum;
  int seenN = 0, seen[64];
  for (;;) {
    int nx = pos + L.D[dir];
    if (blocked(L, s, nx) || (nx != skip && hasBox(s, nx))) break;
    if (bodyAt(s, nx, mover)) break;
    if (L.wind[nx] != NONE && L.wind[nx] == opp(dir)) break;
    if (pitAt(L, s, nx)) {
      if (mover != B_BOX) break;
      u32 bit = 1u << L.spec[nx];
      if (L.deep[nx] && !(s.half & bit)) s.half |= bit;
      else { s.pits &= ~bit; s.half &= ~bit; }
      return -2;
    }
    pos = nx; moved = true;
    int out = portalOut(L, s, pos, mover, skip);
    if (out < 0) break;
    pos = out;
    if (L.wind[pos] != NONE) dir = L.wind[pos];
    else if (!L.ice[pos] && !blown) break;
    int tag = pos * 4 + dir; bool again = false;
    for (int i = 0; i < seenN; i++) again |= seen[i] == tag;
    if (again || seenN == 64) break;
    seen[seenN++] = tag;
  }
  return moved ? pos : -1;
}
// Can a glued pair stand on (a, b), coming from (p, q)?
static bool pairFits(const Level& L, const State& s, int p, int q, int a, int b, int skip = -1) {
  for (int c : {a, b}) {
    if (c == p || c == q || c == skip) continue;
    if (blocked(L, s, c) || hasBox(s, c) || bodyAt(s, c, B_BOX)) return false;
  }
  return true;
}
static void movePairTo(State& s, int p, int q, int a, int b) {
  bool rp = hasRed(s, p), rq = hasRed(s, q);
  dropGlue(s, p);
  relocate(s, p, NONE); relocate(s, q, NONE);
  if (a == NONE) return;
  for (int k = 0; k < 2; k++) {
    u8* l = (k ? rq : rp) ? s.red : s.box; u8& n = (k ? rq : rp) ? s.nr : s.nb;
    l[n++] = k ? b : a; sortList(l, n);
  }
  addGlue(s, a, b);
}
static void dropInto(const Level& L, State& s, int c) {
  u32 bit = 1u << L.spec[c];
  if (L.deep[c] && !(s.half & bit)) s.half |= bit;
  else { s.pits &= ~bit; s.half &= ~bit; }
}
static bool shovePair(const Level& L, State& s, int p, int q, int dir, bool blown) {
  int a = p, b = q; bool sunk = false;
  // Doors and flaps are judged with the pair where it was; its own old cells
  // are the only ones that become free on the way.
  while (!sunk) {
    int c = a + L.D[dir], d = b + L.D[dir]; bool fits = true;
    for (int x : {c, d}) {
      if (x == a || x == b) continue;
      if (blocked(L, s, x) || (x != p && x != q && hasBox(s, x)) || bodyAt(s, x, B_BOX)) fits = false;
    }
    if (!fits) break;
    a = c; b = d;
    sunk = pitAt(L, s, a) && pitAt(L, s, b);
    if (!blown && !(L.ice[a] && L.ice[b])) break;
  }
  if (a == p) return false;
  if (sunk) { dropInto(L, s, a); dropInto(L, s, b); movePairTo(s, p, q, NONE, NONE); }
  else movePairTo(s, p, q, a, b);
  return true;
}
// Set the box at c moving.
static bool shove(const Level& L, State& s, int c, int dir, bool blown = false) {
  int m = mateOf(s, c);
  if (m >= 0) return shovePair(L, s, c, m, dir, blown);
  int r = glide(L, s, c, dir, B_BOX, false, c, blown);
  if (r == -1) return false;
  relocate(s, c, r == -2 ? NONE : r);
  return true;
}
static bool tryMove(const Level& L, State& s, int dir, int who) {
  int origin = body(s, who);
  if (origin == NONE) return false;
  int ahead = origin + L.D[dir];
  if (!hasBox(s, ahead)) {
    int r = glide(L, s, origin, dir, who, false, -9);
    if (r < 0) return false;
    body(s, who) = r;
    return true;
  }
  if (L.wind[ahead] != NONE && L.wind[ahead] == opp(dir)) return false;
  if (!shove(L, s, ahead, dir)) return false;
  int land = ahead, out = portalOut(L, s, land, who, -9);
  if (out >= 0) land = out;
  if (L.wind[land] != NONE) land = glide(L, s, land, L.wind[land], who, true, -9);
  else if (L.ice[land]) land = glide(L, s, land, dir, who, true, -9);
  body(s, who) = land;
  return true;
}
static bool movePair(const Level& L, State& s, int d) {
  if (tryMove(L, s, d, B_PLAYER)) { tryMove(L, s, mir(d), B_TWIN); return true; }
  if (!tryMove(L, s, mir(d), B_TWIN)) return false;
  tryMove(L, s, d, B_PLAYER);
  return true;
}
static bool occupied(const State& s, int c) {
  return s.player == c || s.twin == c || s.echo == c || hasBox(s, c);
}
static void settle(const Level& L, const State& before, State& s) {
  if (s.thin)
    for (int c = 0; c < L.N; c++)
      if (L.spec[c] != NONE && (s.thin >> L.spec[c] & 1) && occupied(before, c) &&
          !occupied(s, c)) {
        s.thin &= ~(1u << L.spec[c]);
        s.pits |= 1u << L.spec[c];
      }
  int pressed = 0;
  for (u8 c : L.buttons) pressed += occupied(s, c) && !occupied(before, c);
  if (pressed & 1) s.flip ^= 1;
  if (s.loot && L.loot[s.player] != NONE)
    for (size_t k = 0; k < L.lootCells.size(); k++)
      if (L.lootCells[k] == s.player && (s.loot >> k & 1)) {
        s.loot &= ~(1 << k);
        s.items[L.loot[s.player]]++;
      }
}
static void advanceEcho(const Level& L, State& s) {
  if (s.echo == NONE || !s.nq) return;
  int d = s.q[0];
  for (int i = 1; i < s.nq; i++) s.q[i - 1] = s.q[i];
  s.q[--s.nq] = 0;
  tryMove(L, s, d, B_ECHO);
}
// the first box in a straight line from the player, or -1
static int inSight(const Level& L, const State& s, int d) {
  for (int p = s.player;;) {
    p += L.D[d];
    if (blocked(L, s, p) || bodyAt(s, p, B_PLAYER)) return -1;
    if (hasBox(s, p)) return p;
  }
}
// actions: A_* above plus a direction; 0-3 are moves
static bool act(const Level& L, State& s, int a, bool taping = false) {
  State before = s;
  int d = a & 3;
  if (a < 4) {
    if (!(s.twin != NONE ? movePair(L, s, d) : tryMove(L, s, d, B_PLAYER))) return false;
  } else if (taping) return false;
  else if (a < 8) {
    if (!s.items[PULL]) return false;
    int back = s.player + L.D[opp(d)], front = s.player + L.D[d];
    if (!hasBox(s, back) || blocked(L, s, front) || hasBox(s, front) || pitAt(L, s, front)) return false;
    if (bodyAt(s, front, B_PLAYER) || (L.wind[front] != NONE && L.wind[front] == opp(d))) return false;
    int m = mateOf(s, back);
    if (m >= 0) {
      int to = m + L.D[d];
      if (!pairFits(L, s, back, m, s.player, to, s.player)) return false;
      movePairTo(s, back, m, s.player, to);
    } else relocate(s, back, s.player);
    s.player = front; s.items[PULL]--;
  } else if (a < 12) {
    int t = s.player + L.D[d];
    if (!s.items[BOMB] || !isWall(L, s, t) || L.voidc[t] || L.frame[t] || s.nc == MAXC) return false;
    s.cut[s.nc++] = t; sortList(s.cut, s.nc); s.items[BOMB]--;
  } else if (a < 16) {
    int p = s.items[SWAP] ? inSight(L, s, d) : -1;
    if (p < 0 || mateOf(s, p) >= 0) return false;
    relocate(s, p, s.player); s.player = p; s.items[SWAP]--;
  } else if (a < 20) {
    int p = s.items[FAN] ? inSight(L, s, d) : -1;
    if (p < 0 || !shove(L, s, p, d, true)) return false;
    s.items[FAN]--;
  } else if (a < 24) {
    int p = s.player + L.D[d];
    if (!s.items[DYE] || !hasBox(s, p)) return false;
    bool red = hasRed(s, p);
    relocate(s, p, NONE);
    if (red) { s.box[s.nb++] = p; sortList(s.box, s.nb); }
    else { s.red[s.nr++] = p; sortList(s.red, s.nr); }
    s.items[DYE]--;
  } else if (a < 28) {
    int p = s.player + L.D[d];
    if (!s.items[PATCH] || !pitAt(L, s, p) || hasBox(s, p)) return false;
    dropInto(L, s, p);
    s.items[PATCH]--;
  } else if (a < 32) {
    int p = s.player + L.D[d], q = p + L.D[d];
    if (!s.items[GLUE] || !hasBox(s, p) || !hasBox(s, q) || s.ng == MAXG) return false;
    if (mateOf(s, p) >= 0 || mateOf(s, q) >= 0) return false;
    addGlue(s, p, q); s.items[GLUE]--;
  } else {
    if (s.anchor == NONE) {
      if (!s.items[ANCHOR]) return false;
      s.anchor = s.player;
    } else {
      int c = s.anchor;
      if (c == s.player || hasBox(s, c) || pitAt(L, s, c) || blocked(L, s, c) || bodyAt(s, c, B_PLAYER)) return false;
      s.player = c; s.anchor = NONE; s.items[ANCHOR]--;
    }
  }
  advanceEcho(L, s);
  settle(L, before, s);
  return true;
}
static bool won(const Level& L, const State& s) {
  for (u8 g : L.goals) {
    if (!hasBox(s, g)) return false;
    if ((bool)L.redgoal[g] != hasRed(s, g)) return false;
  }
  return !L.goals.empty();
}
static void tapes(const Level& L, const State& s, vector<vector<u8>>& out) {
  if (s.echo != NONE || !L.echoLimit || !L.pad[s.player]) return;
  vector<pair<State, vector<u8>>> front{{s, {}}}, grown;
  for (int n = 0; n < L.echoLimit; n++) {
    grown.clear();
    for (auto& f : front)
      for (int d = 0; d < 4; d++) {
        State t = f.first;
        if (!act(L, t, d, true)) continue;
        auto v = f.second; v.push_back(d);
        out.push_back(v); grown.push_back({t, v});
      }
    front.swap(grown);
  }
}

// ---------------------------------------------------------------- parsing

typedef vector<string> Grid;
struct Meta { int items[ITEMS] = {0}; int echo = 0, dark = 0; };

static bool in(char c, const char* set) { return c && strchr(set, c); }

static bool build(const Grid& g, const Meta& m, Level& L, State& s) {
  size_t w = 0;
  for (auto& r : g) w = max(w, r.size());
  L = Level(); L.W = w + 2; L.H = g.size() + 2; L.N = L.W * L.H;
  if (L.N > 254) return false;
  L.D[0] = -L.W; L.D[1] = L.W; L.D[2] = -1; L.D[3] = 1;
  string cells(L.N, ' ');
  for (size_t y = 0; y < g.size(); y++)
    for (size_t x = 0; x < g[y].size(); x++) cells[(y + 1) * L.W + x + 1] = g[y][x];
  vector<u8> z(L.N, 0), e(L.N, NONE);
  L.solid = L.voidc = L.frame = L.goal = L.redgoal = L.deep = L.ice = L.plate = L.door = L.pad = z;
  L.portal = L.wind = L.loot = L.spec = L.flap = e;
  vector<int> st{0};
  while (!st.empty()) {
    int c = st.back(); st.pop_back();
    if (L.voidc[c] || cells[c] != ' ') continue;
    L.voidc[c] = 1;
    int x = c % L.W, y = c / L.W;
    if (x) st.push_back(c - 1);
    if (x < L.W - 1) st.push_back(c + 1);
    if (y) st.push_back(c - L.W);
    if (y < L.H - 1) st.push_back(c + L.W);
  }
  memset(&s, 0, sizeof s);
  s.player = s.twin = s.echo = s.anchor = NONE;
  vector<int> A, B;
  for (int c = 0; c < L.N; c++) {
    char ch = cells[c];
    if (L.voidc[c]) { L.solid[c] = 1; continue; }
    if (ch == '#') {
      L.solid[c] = 1;
      for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++)
        if (L.voidc[c + dy * L.W + dx]) L.frame[c] = 1;
      continue;
    }
    for (int d = 0; d < 4; d++) if (L.voidc[c + L.D[d]]) return false;
    if (in(ch, "@+a")) { if (s.player != NONE) return false; s.player = c; }
    if (ch == 'M') s.twin = c;
    if (in(ch, ".+*!R&%")) { L.goal[c] = 1; L.goals.push_back(c); }
    if (in(ch, "R&%")) L.redgoal[c] = 1;
    if (in(ch, "$*%bPT")) { if (s.nb == MAXB) return false; s.box[s.nb++] = c; }
    if (in(ch, "r&!")) { if (s.nr == MAXR) return false; s.red[s.nr++] = c; }
    if (in(ch, "~ba")) L.ice[c] = 1;
    if (in(ch, "pP")) { L.plate[c] = 1; L.plates.push_back(c); L.nplates++; }
    if (ch == '|') L.door[c] = 1;
    if (ch == 'E') L.pad[c] = 1;
    if (ch == '1') A.push_back(c);
    if (ch == '2') B.push_back(c);
    if (in(ch, "^v<>")) L.wind[c] = ch == '^' ? UP : ch == 'v' ? DOWN : ch == '<' ? LEFT : RIGHT;
    if (ch == 'F') L.flap[c] = 0;
    if (ch == 'f') L.flap[c] = 1;
    if (ch == 'B') L.buttons.push_back(c);
    if (in(ch, ITEM_CH)) {
      if (L.lootCells.size() == 16) return false;
      L.loot[c] = strchr(ITEM_CH, ch) - ITEM_CH;
      s.loot |= 1 << L.lootCells.size(); L.lootCells.push_back(c);
    }
    if (in(ch, "oOtT")) {
      if (L.nspec == 32) return false;
      u32 bit = 1u << L.nspec; L.spec[c] = L.nspec++;
      if (in(ch, "oO")) s.pits |= bit; else s.thin |= bit;
      if (ch == 'O') L.deep[c] = 1;
    }
  }
  if (s.player == NONE || A.size() != B.size()) return false;
  for (size_t i = 0; i < A.size(); i++) { L.portal[A[i]] = B[i]; L.portal[B[i]] = A[i]; }
  int rg = 0;
  for (u8 g2 : L.goals) rg += L.redgoal[g2];
  int pg = (int)L.goals.size() - rg, dyes = m.items[DYE];
  for (u8 c : L.lootCells) dyes += L.loot[c] == DYE;
  if (s.nr + s.nb > MAXB || s.nr + s.nb < rg + pg) return false;
  if (max(0, rg - s.nr) + max(0, pg - s.nb) > dyes) return false;
  for (int i = 0; i < ITEMS; i++) s.items[i] = m.items[i];
  L.echoLimit = min(m.echo, MAXQ); L.dark = m.dark;
  return true;
}

// ----------------------------------------------------------------- solver

struct Step { int a; vector<u8> tape; };
struct Result {
  int par = -1;          // -1 unsolvable, -2 too many states
  int states = 0, pushes = 0, switches = 0, odd = 0, uses = 0, visited = 0, rating = 0;
  bool ok = false;       // mechanics essential, not solvable at a glance
  vector<Step> line;
};

struct Search {
  vector<State> st; vector<int> par, cost, act_; vector<int> table;
  map<int, vector<u8>> tape;   // state id -> tape that created it
  size_t mask = 0;
  void reset() {
    st.clear(); par.clear(); cost.clear(); act_.clear(); tape.clear();
    if (table.empty()) table.assign(1 << 16, -1);
    else fill(table.begin(), table.end(), -1);
    mask = table.size() - 1;
  }
  int find(const State& s) {
    size_t h = hashState(s) & mask;
    while (table[h] >= 0) { if (st[table[h]] == s) return table[h]; h = (h + 1) & mask; }
    return -1 - (int)h;
  }
  int add(const State& s, int p, int c, int a) {
    if (st.size() * 2 > table.size()) {
      table.assign(table.size() * 2, -1); mask = table.size() - 1;
      for (size_t i = 0; i < st.size(); i++) {
        size_t h = hashState(st[i]) & mask;
        while (table[h] >= 0) h = (h + 1) & mask;
        table[h] = i;
      }
    }
    int slot = find(s);
    int id = st.size();
    table[-1 - slot] = id;
    st.push_back(s); par.push_back(p); cost.push_back(c); act_.push_back(a);
    return id;
  }
};

// Least pushes from a cell to any goal of one colour, on the same generous
// graph solver/deadlock.py uses: doors open, pits filled, glides free.
// Unreached cells (INF) are places no box of that colour can come back from.
static const int FAR = 9999;
// `loose`: for a glued box, which its mate can drag along: no pusher needed,
// and pinwheels and portals mean nothing to it.
static void pushTable(const Level& L, bool red, vector<int>& d, const State* cuts = nullptr, bool anyCut = false, bool loose = false) {
  auto solid = [&](int c) {
    if (!L.solid[c]) return false;
    if (cuts && !isWall(L, *cuts, c)) return false;
    return !(anyCut && !L.voidc[c] && !L.frame[c]);
  };
  d.assign(L.N, FAR);
  vector<int> now, later;
  for (u8 g : L.goals) if ((bool)L.redgoal[g] == red) { d[g] = 0; now.push_back(g); }
  for (int cost = 0; !now.empty(); cost++) {
    while (!now.empty()) {
      int c = now.back(); now.pop_back();
      if (d[c] < cost) continue;
      int lands[2] = {c, loose || L.portal[c] == NONE ? -1 : L.portal[c]};
      for (int land : lands) if (land >= 0)
        for (int k = 0; k < 4; k++) {
          if (!loose && L.wind[land] != NONE && L.wind[land] == opp(k)) continue;
          int p = land - L.D[k];
          if (solid(p)) continue;
          bool carried = !loose && L.wind[p] != NONE && L.wind[p] == k;
          if (!loose && !carried && solid(p - L.D[k])) continue;
          int step = carried || L.ice[p] ? 0 : 1;
          if (cost + step < d[p]) { d[p] = cost + step; (step ? later : now).push_back(p); }
        }
    }
    now.swap(later);
  }
}

// What a solution asks of the player, read off the solution itself.  Mirrors
// solver/rating.py, which is where the numbers are explained.
struct Shift { int a, b, c, d; };        // cells left (a, b), cells entered (c, d)
static vector<Shift> moved(const Level& L, const State& s, const State& n) {
  vector<Shift> out;
  auto lacks = [](const State& t, const u8* g) {
    for (int i = 0; i < t.ng; i++) if (t.glue[i][0] == g[0] && t.glue[i][1] == g[1]) return false;
    return true;
  };
  auto inside = [](const vector<const u8*>& v, int c) {
    for (auto g : v) if (g[0] == c || g[1] == c) return true;
    return false;
  };
  vector<const u8*> old, now; vector<int> from, to;
  for (int i = 0; i < s.ng; i++) if (lacks(n, s.glue[i])) old.push_back(s.glue[i]);
  for (int i = 0; i < n.ng; i++) if (lacks(s, n.glue[i])) now.push_back(n.glue[i]);
  auto scan = [&](const State& x, const State& y, const vector<const u8*>& skip, vector<int>& v) {
    for (int red = 0; red < 2; red++) {
      const u8* l = red ? x.red : x.box; int k = red ? x.nr : x.nb;
      for (int i = 0; i < k; i++) if (!hasBox(y, l[i])) v.push_back(l[i]);
    }
    if (v.empty()) return false;
    v.erase(remove_if(v.begin(), v.end(), [&](int c) { return inside(skip, c); }), v.end());
    sort(v.begin(), v.end());
    return true;
  };
  bool left = scan(s, n, old, from), came = scan(n, s, now, to);
  if (!left && !came) return out;
  for (size_t k = 0; k < old.size(); k++)
    out.push_back({old[k][0], old[k][1], k < now.size() ? now[k][0] : -1, k < now.size() ? now[k][1] : -1});
  for (size_t k = 0; k < from.size(); k++) out.push_back({from[k], -1, k < to.size() ? to[k] : -1, -1});
  return out;
}
static void measure(const Level& L, const vector<State>& path, vector<int>* dist, Result& R) {
  int la = -1, lb = -1; vector<u8> seen(L.N, 0);
  for (size_t i = 1; i < path.size(); i++) {
    const State &a = path[i - 1], &b = path[i];
    if (R.line[i - 1].a >= 4) R.uses++;
    if (a.flip != b.flip) R.uses++;
    seen[b.player] = 1;
    for (const Shift& m : moved(L, a, b)) {
      bool red = hasRed(a, m.a), two = m.b >= 0;
      auto part = [&](int c) { return c < 0 || c == m.a || c == m.b; };
      R.pushes++;
      if (la < 0 || !part(la) || !part(lb)) R.switches++;
      la = m.c; lb = m.d;
      if (m.c < 0) { R.uses++; continue; }
      const vector<int>& t = dist[red + 2 * two];
      if (min(FAR, t[m.c] + (two ? t[m.d] : 0)) > min(FAR, t[m.a] + (two ? t[m.b] : 0))) R.odd++;
      if (L.ice[m.c] || (!two && (L.portal[m.c] != NONE || L.wind[m.c] != NONE))) R.uses++;
    }
  }
  for (int c = 0; c < L.N; c++) R.visited += seen[c];
  R.rating = (10 * R.pushes + 40 * R.switches + 60 * R.odd + 20 * R.uses + 4 * R.par + (L.dark ? 160 : 0));
}

static Result solve(const Level& L, const State& s0, int maxStates, int maxPar = 9999) {
  static thread_local Search S;
  S.reset();
  Result R;
  if (won(L, s0)) { R.par = 0; return R; }
  bool anyItem = s0.loot;
  for (int i = 0; i < ITEMS; i++) {
    anyItem |= s0.items[i] > 0;
    for (u8 c : L.lootCells) anyItem |= L.loot[c] == i;
  }
  bool pair = s0.twin != NONE || L.echoLimit;
  // plain, red; then the same for glued boxes, if there is any glue
  bool sticky = s0.items[GLUE] || count(L.loot.begin(), L.loot.end(), GLUE);
  int tabs = sticky ? 4 : 2;
  vector<int> tab[4]; int need[2] = {0, 0};
  for (int k = 0; k < tabs; k++) pushTable(L, k & 1, tab[k], nullptr, false, k > 1);
  for (u8 g : L.goals) need[L.redgoal[g]]++;
  // Cutting a wall opens ways, so the tables depend on what was cut; while
  // scissors are left every wall that could go counts as gone.
  map<u64, array<vector<int>, 4>> opened;
  auto tables = [&](const State& s, bool anyCut) -> const vector<int>* {
    if (!s.nc && !anyCut) return tab;
    u64 key = anyCut;
    if (!anyCut) for (int i = 0; i < s.nc; i++) key = key << 8 | s.cut[i];
    auto it = opened.find(key);
    if (it == opened.end()) {
      it = opened.emplace(key, array<vector<int>, 4>()).first;
      for (int k = 0; k < tabs; k++) pushTable(L, k & 1, it->second[k], anyCut ? nullptr : &s, anyCut, k > 1);
    }
    return it->second.data();
  };
  // Admissible moves left, FAR = dead.  An item gets hold of one box, or of
  // two once there is glue; the boxes it never touched have to be pushed the
  // whole way.  So with W to touch the W dearest boxes are free.  Counted in
  // half pushes, because a push that moves a pair moves two boxes.
  auto bound = [&](const State& s) {
    int left[ITEMS];
    for (int i = 0; i < ITEMS; i++) left[i] = s.items[i];
    if (s.loot) for (size_t k = 0; k < L.lootCells.size(); k++)
      if (s.loot >> k & 1) left[L.loot[L.lootCells[k]]]++;
    int both = s.ng || left[GLUE] ? 2 : 1;
    int wild = (left[PULL] + left[FAN]) * both + 2 * left[GLUE] + left[SWAP] + left[DYE];
    if (s.nb + s.nr < need[0] + need[1]) return FAR;
    const vector<int>* t = tables(s, left[BOMB] > 0);
    int v[2 * MAXB], n = 0, total = 0, lack = 0;
    for (int red = 0; red < 2; red++) {
      const u8* a = red ? s.red : s.box; int have = red ? s.nr : s.nb, from = n;
      for (int i = 0; i < have; i++) {
        bool mated = s.ng && mateOf(s, a[i]) >= 0;
        int x = t[red + 2 * mated][a[i]];
        v[n++] = x >= FAR || mated ? x : 2 * x;
      }
      sort(v + from, v + n);
      if (have < need[red]) lack += need[red] - have;
      n = min(n, from + need[red]);
    }
    if (lack > left[DYE]) return FAR;
    sort(v, v + n);
    n -= min(n, wild - lack);
    for (int i = 0; i < n; i++) { if (v[i] >= FAR) return FAR; total += v[i]; }
    total = (total + 1) / 2;
    if (pair) total = (total + 1) / 2;
    return total || won(L, s) ? total : 1;
  };
  int h0 = bound(s0);
  if (h0 >= FAR) return R;
  vector<vector<pair_t>> layer(h0 + 2);
  layer[h0].push_back({S.add(s0, -1, 0, -1), 0});
  int goalId = -1;
  for (size_t f = 0; f < layer.size() && goalId < 0; f++) {
    if ((int)f > maxPar) { R.par = -2; R.states = S.st.size(); return R; }
    // last in, first out: within one f that goes deep first
    while (!layer[f].empty()) {
      pair_t top_ = layer[f].back(); layer[f].pop_back();
      int id = top_.first, g = top_.second;
      if (S.cost[id] < g) continue;
      State cur = S.st[id];
      if (won(L, cur)) { goalId = id; break; }
      auto relax = [&](const State& n, int c, int a, const vector<u8>* tp) {
        int k = S.find(n);
        if (k >= 0) {
          if (S.cost[k] <= c) return;
        }
        int h = bound(n);
        if (h >= FAR) return;
        if (k >= 0) { S.cost[k] = c; S.par[k] = id; S.act_[k] = a; }
        else k = S.add(n, id, c, a);
        if (tp) S.tape[k] = *tp;
        size_t b = max((size_t)(c + h), f);
        if (layer.size() <= b) layer.resize(b + 1);
        layer[b].push_back({k, c});
      };
      int top = anyItem ? A_PIN + 1 : 4;
      for (int a = 0; a < top; a++) {
        State n = cur;
        if (act(L, n, a)) relax(n, g + 1, a, nullptr);
      }
      if (L.echoLimit && cur.echo == NONE && L.pad[cur.player]) {
        vector<vector<u8>> ts; tapes(L, cur, ts);
        for (auto& t : ts) {
          State n = cur; n.echo = cur.player; n.nq = t.size();
          for (size_t i = 0; i < t.size(); i++) n.q[i] = t[i];
          relax(n, g + t.size(), A_TAPE, &t);
        }
      }
      if ((int)S.st.size() > maxStates) { R.par = -2; R.states = S.st.size(); return R; }
    }
  }
  R.states = S.st.size();
  if (goalId < 0) return R;
  R.par = S.cost[goalId];
  vector<int> ids;
  for (int i = goalId; i >= 0; i = S.par[i]) ids.push_back(i);
  reverse(ids.begin(), ids.end());
  vector<State> path;
  for (int i : ids) path.push_back(S.st[i]);
  for (size_t i = 1; i < ids.size(); i++) {
    Step sp{S.act_[ids[i]], {}};
    if (sp.a == A_TAPE) sp.tape = S.tape[ids[i]];
    R.line.push_back(sp);
  }
  measure(L, path, tab, R);
  return R;
}

// "Seen at a glance": can the level be won by taking the boxes one after
// another, each in a single run, never coming back to one?  Boxes that were
// left are treated as nailed down.  1 yes, 0 no, -1 gave up.
struct SweepNode {
  State s; u8 cur, cur2, n, nailed[MAXB], pad[4];
  bool operator==(const SweepNode& o) const { return !memcmp(this, &o, sizeof o); }
};
static_assert(sizeof(SweepNode) == 80, "no hidden padding");
struct SweepHash {
  size_t operator()(const SweepNode& k) const {
    u64 h = hashState(k.s), w[2];
    memcpy(w, &k.cur, 16);
    for (u64 x : w) { h = (h ^ x) * 0x9E3779B97F4A7C15ULL; h ^= h >> 32; }
    return h;
  }
};
static int sweeps(const Level& L, const State& s0, int cap) {
  bool bells = L.echoLimit && count(L.pad.begin(), L.pad.end(), 1);
  if (s0.twin != NONE || bells) return 0;       // two bodies: no such notion
  SweepNode a; memset(&a, 0, sizeof a); a.s = s0; a.cur = a.cur2 = NONE;
  unordered_set<SweepNode, SweepHash> seen{a};
  vector<SweepNode> stack{a};
  while (!stack.empty()) {
    SweepNode n = stack.back(); stack.pop_back();
    if (won(L, n.s)) return 1;
    if ((int)seen.size() > cap) return -1;
    for (int act_ = 0; act_ <= A_PIN; act_++) {
      SweepNode m = n;
      if (!act(L, m.s, act_)) continue;
      auto step = moved(L, n.s, m.s);
      if (!step.empty()) {
        Shift t = step[0];
        auto isNailed = [&](int c) { return c >= 0 && find(m.nailed, m.nailed + m.n, c) != m.nailed + m.n; };
        if (isNailed(t.a) || isNailed(t.b)) continue;
        auto part = [&](u8 c) { return c == NONE || c == t.a || c == t.b; };
        if (!part(m.cur) || !part(m.cur2)) {
          for (u8 c : {m.cur, m.cur2}) if (c != NONE && !isNailed(c)) m.nailed[m.n++] = c;
          sortList(m.nailed, m.n);
          int open = 0;                      // left for the boxes still free
          for (u8 g : L.goals) open += find(m.nailed, m.nailed + m.n, g) == m.nailed + m.n;
          if (open > m.s.nb + m.s.nr - m.n) continue;
        }
        m.cur = t.c < 0 ? NONE : t.c; m.cur2 = t.d < 0 ? NONE : t.d;
      }
      if (seen.insert(m).second) stack.push_back(m);
    }
  }
  return 0;
}

static string lineText(const Result& R) {
  string o; const char* N = "UDLR";
  for (auto& s : R.line) {
    if (s.a < 4) o += N[s.a];
    else if (s.a < A_PIN) { o += "?pbsfdkg"[s.a / 4]; o += N[s.a & 3]; }
    else if (s.a == A_PIN) o += 'a';
    else { o += "e("; for (u8 d : s.tape) o += N[d]; o += ')'; }
  }
  return o;
}

// ------------------------------------------------------------------ input

static void readMeta(const string& line, Meta& m) {
  size_t c = line.find(':');
  if (c == string::npos) return;
  string k, v = line.substr(c + 1);
  for (char ch : line.substr(1, c - 1)) if (ch != ' ') k += ch;
  if (k == "echo") m.echo = atoi(v.c_str());
  if (k == "dark") m.dark = atoi(v.c_str());
  if (k == "items") {
    const char* names[ITEMS] = {"pull=", "bomb=", "anchor=", "swap=", "fan=", "dye=", "patch=", "glue="};
    for (int i = 0; i < ITEMS; i++) {
      size_t p = v.find(names[i]);
      if (p != string::npos) m.items[i] = atoi(v.c_str() + p + strlen(names[i]));
    }
  }
}

// ------------------------------------------------------------------- grow
//
// A recipe is a level text whose silhouette and fixed pieces are given, plus
// a list of loose pieces.  Annealing moves the loose pieces around and keeps
// what scores well.  Pieces listed under `pairs` are placed together with
// their mirror image, which is what keeps the boards looking cut from folded
// paper.

struct Piece { char ch; bool paired; int c, m; };

struct Recipe {
  Grid base; Meta meta; string loose, pairs; char axis = 'x';
  int lo = 0, hi = 9999, parHi = 120; string need; int free = 0;
};

static string mirrorChar(char ch, char axis) {
  // axis x: left-right fold, y: top-bottom fold, r: half turn
  if (axis != 'y') { if (ch == '<') return ">"; if (ch == '>') return "<"; }
  if (axis != 'x') { if (ch == '^') return "v"; if (ch == 'v') return "^"; }
  return string(1, ch);
}

static bool strip(const Grid& g, const string& what, const string& to, Grid& out) {
  out = g; bool any = false;
  for (auto& r : out) for (auto& ch : r) {
    size_t p = what.find(ch);
    if (p != string::npos) { ch = to[p]; any = true; }
  }
  return any;
}

struct Judge {
  const Recipe& R; int cap; long evals = 0;
  Result last;
  int run(const Grid& g, const Meta& m, Result* keep = nullptr, int maxPar = 9999) {
    Level L; State s;
    if (!build(g, m, L, s)) return -3;
    Result r = solve(L, s, cap, maxPar);
    if (keep) *keep = r;
    return r.par;
  }
  // Without its tool a level has to be impossible, or at least a quarter
  // longer than with it.
  bool mustHave(const Grid& g, const Meta& m, int par) {
    Level L; State s;
    if (!build(g, m, L, s)) return true;                // colours no longer add up
    Result r = solve(L, s, cap, par + (par + 3) / 4 - 1);
    return r.par == -1 || (r.par == -2 && r.states <= cap);
  }
  // each letter of `need` names a mechanic that must matter
  bool needed(const Grid& g, int par) {
    Grid h; Meta m = R.meta;
    for (char n : R.need) {
      int p;
      switch (n) {
        case 'i': strip(g, "~ba", " $@", h); p = run(h, m); if (p > 0 && p <= par + 1) return false; break;
        case 'w': strip(g, "^v<>", "    ", h); p = run(h, m); if (p > 0 && p >= par - 1 && p <= par + 1) return false; break;
        case 'W': strip(g, "^v<>", "    ", h); p = run(h, m); if (p != -1) return false; break;
        case 't': strip(g, "t", " ", h); p = run(h, m); if (p == par) return false; break;
        case 'd': strip(g, "|", "#", h); p = run(h, m); if (p != -1) return false;
                  strip(g, "|", " ", h); p = run(h, m); if (p == par) return false; break;
        case 'q': strip(g, "12", "##", h); p = run(h, m); if (p != -1) return false; break;
        case 'c': strip(g, "rR&!%", "$.***", h); p = run(h, m); if (p == par) return false; break;
        case 'm': strip(g, "M", " ", h); p = run(h, m); if (p != -1) return false; break;
        case 'e': m.echo = 0; p = run(g, m); if (p != -1) return false; m = R.meta; break;
        case 'f': strip(g, "B", " ", h); if (!mustHave(h, m, par)) return false;
                  strip(g, "Ff", "  ", h); p = run(h, m); if (p == par) return false; break;
        case 'H': case 'S': case 'A': case 'X': case 'N': case 'D': case 'K': case 'G':
          m.items[strchr(ITEM_CH, n) - ITEM_CH] = 0; strip(g, string(1, n), " ", h);
          if (!mustHave(h, m, par)) return false;
          m = R.meta; break;
        case 'o': strip(g, "oO", "##", h); if (!mustHave(h, m, par)) return false; break;
      }
    }
    return true;
  }
  // `floor`: below this the candidate loses anyway, so skip the extra solves
  double score(const Grid& g, Result& r, double floor = -1e9) {
    evals++;
    int p = run(g, R.meta, &r, R.parHi + 12);   // longer ones lose anyway
    if (p <= 0) return -1000;
    // Within the wanted difficulty, thought beats length: few steps, many
    // changes of mind, the whole board used.
    double v = 40 + 3.0 * r.odd + 2.0 * r.switches + 0.5 * min(r.uses, 24)
             - 0.2 * p + 14.0 * r.visited / max(1, R.free);
    if (r.rating < R.lo) v -= 0.12 * (R.lo - r.rating);
    if (r.rating > R.hi) v -= 0.12 * (r.rating - R.hi);
    if (p > R.parHi) v -= 1.5 * (p - R.parHi);
    r.ok = false;
    if (v <= floor) return v;
    Level L; State s; build(g, R.meta, L, s);
    r.ok = needed(g, p) && sweeps(L, s, 250000) == 0;
    if (r.ok) return v;
    // First of all a board has to qualify.  Until it does, only follow what
    // leads there: boxes that are worked on in turns, pushes the wrong way.
    return -400 + 3.0 * r.odd + 2.0 * (r.switches - s.nb - s.nr) + 0.5 * min(r.uses, 24);
  }
};

static Recipe readRecipe(istream& is) {
  Recipe R; string line;
  while (getline(is, line)) {
    if (!line.empty() && line[0] == ';') {
      readMeta(line, R.meta);
      size_t c = line.find(':');
      string k = line.substr(1, c - 1), v = line.substr(c + 1);
      k.erase(remove(k.begin(), k.end(), ' '), k.end());
      string t = v; t.erase(remove(t.begin(), t.end(), ' '), t.end());
      if (k == "loose") R.loose = t;
      if (k == "pairs") R.pairs = t;
      if (k == "axis") R.axis = t[0];
      if (k == "need") R.need = t;
      if (k == "rate") sscanf(v.c_str(), "%d-%d", &R.lo, &R.hi);
      if (k == "longest") R.parHi = atoi(v.c_str());
    } else if (line.find_first_not_of(" \r") != string::npos) R.base.push_back(line);
  }
  return R;
}

static void grow(u32 seed, double seconds, int cap) {
  Recipe R = readRecipe(cin);
  size_t w = 0;
  for (auto& r : R.base) w = max(w, r.size());
  for (auto& r : R.base) r.resize(w, ' ');
  int h = R.base.size();
  // outside blanks are not placeable: flood them
  vector<u8> out(w * h, 0); vector<int> st;
  for (int y = 0; y < h; y++) for (size_t x = 0; x < w; x++)
    if (!x || !y || x == w - 1 || y == h - 1) st.push_back(y * w + x);
  while (!st.empty()) {
    int c = st.back(); st.pop_back();
    if (out[c] || R.base[c / w][c % w] != ' ') continue;
    out[c] = 1;
    if (c % w) st.push_back(c - 1);
    if (c % w < w - 1) st.push_back(c + 1);
    if (c >= (int)w) st.push_back(c - w);
    if (c < (int)(w * (h - 1))) st.push_back(c + w);
  }
  vector<int> open;
  for (size_t c = 0; c < w * h; c++) if (!out[c] && R.base[c / w][c % w] == ' ') open.push_back(c);
  R.free = 0;
  for (size_t c = 0; c < w * h; c++) if (!out[c] && R.base[c / w][c % w] != '#') R.free++;
  mt19937 rng(seed);
  auto mirrorCell = [&](int c) {
    int x = c % w, y = c / w;
    if (R.axis == 'x') x = w - 1 - x; else if (R.axis == 'y') y = h - 1 - y;
    else { x = w - 1 - x; y = h - 1 - y; }
    return (int)(y * w + x);
  };
  Judge J{R, cap};
  vector<Piece> P;
  for (char ch : R.pairs) P.push_back({ch, true, -1, -1});
  for (char ch : R.loose) P.push_back({ch, false, -1, -1});
  auto place = [&](vector<Piece>& p, size_t i, vector<char>& used) {
    for (int tries = 0; tries < 60; tries++) {
      int c = open[rng() % open.size()];
      if (used[c]) continue;
      if (p[i].paired) {
        int m = mirrorCell(c);
        if (m == c || used[m] || R.base[m / w][m % w] != ' ' || out[m]) continue;
        p[i].c = c; p[i].m = m; used[c] = used[m] = 1; return true;
      }
      p[i].c = c; p[i].m = -1; used[c] = 1; return true;
    }
    return false;
  };
  auto paint = [&](const vector<Piece>& p) {
    Grid g = R.base;
    for (auto& q : p) {
      if (q.c < 0) continue;
      g[q.c / w][q.c % w] = q.ch;
      if (q.m >= 0) g[q.m / w][q.m % w] = mirrorChar(q.ch, R.axis)[0];
    }
    return g;
  };
  auto t0 = chrono::steady_clock::now();
  auto elapsed = [&] { return chrono::duration<double>(chrono::steady_clock::now() - t0).count(); };
  double bestV = -1e9; Grid bestG; Result bestR; vector<Piece> bestP;
  if (P.empty()) { bestG = R.base; bestV = J.score(bestG, bestR); seconds = 0; }  // nothing to place
  while (elapsed() < seconds) {
    vector<Piece> cur = P; vector<char> used(w * h, 0); bool ok = true;
    for (size_t i = 0; i < cur.size() && ok; i++) ok = place(cur, i, used);
    if (!ok) continue;
    Result r; double v = J.score(paint(cur), r);
    double T = 6; int stale = 0, lost = 0;
    while (elapsed() < seconds && stale < 700) {
      vector<Piece> nxt = cur;
      int k = 1 + (rng() % 4 == 0) + (rng() % 8 == 0);
      vector<size_t> pick;
      while (k--) pick.push_back(rng() % nxt.size());
      vector<char> u(w * h, 0);
      for (size_t i = 0; i < nxt.size(); i++)
        if (find(pick.begin(), pick.end(), i) == pick.end()) { u[nxt[i].c] = 1; if (nxt[i].m >= 0) u[nxt[i].m] = 1; }
      sort(pick.begin(), pick.end()); pick.erase(unique(pick.begin(), pick.end()), pick.end());
      bool good = true;
      for (size_t i : pick) good = good && place(nxt, i, u);
      if (!good) { stale++; continue; }
      // small searches first: thousands of boards an hour are worth more
      // than a few big ones while the layout is still taking shape
      J.cap = max(4000.0, cap * min(1.0, pow(30.0, elapsed() / seconds / 0.6 - 1)));
      Result nr; double nv = J.score(paint(nxt), nr, v - 8 * T);
      if (nv > v) stale = 0; else stale++;
      if (nv >= v || exp((nv - v) / T) > (rng() % 100000) / 1e5) { cur = nxt; v = nv; r = nr; }
      if (r.ok && v > bestV) { bestV = v; bestG = paint(cur); bestR = r; bestP = cur; }
      // stay hot until the board qualifies, and start over if it never does
      if (v > -300) T = max(0.4, T * 0.997), lost = 0;
      else if (++lost > 1500) break;
    }
  }
  J.cap = cap;
  // polish: a piece whose absence changes nothing is clutter, take it off
  for (auto& q : bestP) {
    if (!strchr("#~toO^v<>FfB", q.ch)) continue;
    Piece was = q; q.c = -1;
    Result r; double v = J.score(paint(bestP), r);
    if (r.ok && r.par == bestR.par && v >= bestV - 4) { bestG = paint(bestP); bestR = r; bestV = v; }
    else q = was;
  }
  if (!bestR.ok) { printf("; FAILED evals=%ld\n", J.evals); return; }
  printf("; score: %.1f\n; par: %d\n; rating: %d\n; stats: states=%d pushes=%d switches=%d odd=%d uses=%d evals=%ld\n; solution: %s\n",
         bestV, bestR.par, bestR.rating, bestR.states, bestR.pushes, bestR.switches, bestR.odd, bestR.uses, J.evals, lineText(bestR).c_str());
  if (R.meta.echo) printf("; echo: %d\n", R.meta.echo);
  if (R.meta.dark) printf("; dark: %d\n", R.meta.dark);
  auto& it = R.meta.items;
  if (any_of(it, it + ITEMS, [](int n) { return n > 0; }))
    printf("; items: pull=%d,bomb=%d,anchor=%d,swap=%d,fan=%d,dye=%d,patch=%d,glue=%d\n", it[0], it[1], it[2], it[3], it[4], it[5], it[6], it[7]);
  for (auto& row : bestG) { string t = row; t.erase(t.find_last_not_of(' ') + 1); puts(t.c_str()); }
}

// ------------------------------------------------------------------- main

static void dump(const Level& L, const State& s) {
  auto list = [](const u8* a, int n) { string o; for (int i = 0; i < n; i++) o += (i ? "," : "") + to_string(a[i]); return o; };
  vector<u8> pits, half, thin, loot;
  for (int c = 0; c < L.N; c++) if (L.spec[c] != NONE) {
    if (s.pits >> L.spec[c] & 1) pits.push_back(c);
    if (s.half >> L.spec[c] & 1) half.push_back(c);
    if (s.thin >> L.spec[c] & 1) thin.push_back(c);
  }
  for (size_t k = 0; k < L.lootCells.size(); k++) if (s.loot >> k & 1) loot.push_back(L.lootCells[k]);
  auto one = [](u8 v) { return v == NONE ? -1 : (int)v; };
  vector<u8> glue(&s.glue[0][0], &s.glue[0][0] + 2 * s.ng);
  printf("%d|%s|%s|%s|%s|%s|%s|%s|%s|%d|%d|%d|%d|%s|%s\n", s.player, list(s.box, s.nb).c_str(), list(s.red, s.nr).c_str(),
         list(pits.data(), pits.size()).c_str(), list(half.data(), half.size()).c_str(), list(thin.data(), thin.size()).c_str(),
         list(s.cut, s.nc).c_str(), list(s.items, ITEMS).c_str(), list(loot.data(), loot.size()).c_str(), s.flip, one(s.anchor), one(s.twin), one(s.echo),
         list(s.q, s.nq).c_str(), list(glue.data(), glue.size()).c_str());
}

int main(int argc, char** argv) {
  string mode = argc > 1 ? argv[1] : "";
  if (mode == "grow") { grow(atoi(argv[2]), atof(argv[3]), atoi(argv[4])); return 0; }
  Grid g; Meta m; string line;
  while (getline(cin, line)) {
    if (!line.empty() && line[0] == ';') readMeta(line, m);
    else if (line.find_first_not_of(" \r") != string::npos) g.push_back(line);
  }
  Level L; State s;
  if (!build(g, m, L, s)) { puts("BAD LEVEL"); return 1; }
  if (mode == "fuzz") {
    mt19937 rng(atoi(argv[2]));
    dump(L, s);
    for (int i = 0; i < atoi(argv[3]); i++) {
      if (L.echoLimit && s.echo == NONE && L.pad[s.player] && rng() % 2) {
        vector<vector<u8>> ts; tapes(L, s, ts);
        printf("T %zu\n", ts.size());
        if (!ts.empty()) {
          auto t = ts[rng() % ts.size()];
          s.echo = s.player; s.nq = t.size();
          for (size_t k = 0; k < t.size(); k++) s.q[k] = t[k];
          printf("E "); for (u8 d : t) putchar("UDLR"[d]); putchar(' '); dump(L, s);
        }
        continue;
      }
      int a = rng() % 3 ? rng() % 4 : rng() % (A_PIN + 1);
      State n = s;
      bool ok = act(L, n, a);
      if (ok) s = n;
      printf("%d %d ", a, ok); dump(L, s);
    }
  } else if (mode == "solve") {
    Result r = solve(L, s, argc > 2 ? atoi(argv[2]) : 5000000);
    printf("par=%d rating=%d sweep=%d states=%d pushes=%d switches=%d odd=%d uses=%d\n%s\n", r.par, r.rating, sweeps(L, s, 300000), r.states, r.pushes, r.switches, r.odd, r.uses, lineText(r).c_str());
  }
}
