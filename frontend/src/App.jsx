import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { api, get, set, mapsSearch, mapsRoute, googleSearch, photoURL } from "./api.js";

const AREAS = ["Uptown", "South End", "NoDa", "Southpark", "Plaza Midwood"];
const NAV = [["home", "⌂", "Home"], ["search", "⌕", "Search"], ["plan", "▦", "Plan"], ["saved", "♥", "Saved"]];

const FOOD = ["Coffee", "Restaurants", "Brunch", "Dessert"];
const TABS = [
  { id: "new", label: "What’s New", cats: FOOD, query: "best restaurants cafes and bars" },
  { id: "soon", label: "Coming Soon" },
  { id: "food", label: "Food & Drink", cats: FOOD, query: "best restaurants cafes and bars" },
  { id: "night", label: "Nightlife", cats: ["Nightlife"], events: /night|music|concert|party/i, query: "best bars and nightlife" },
  { id: "pop", label: "Pop-ups", events: /pop|market|festival/i },
];
const notExample = p => !/^example /i.test(p.name);

// Google results -> saved versions where we have them, minus anything already on screen.
const resolve = (found, places, skip = []) => {
  const skipIds = new Set(skip.map(p => p.placeID));
  return found.map(g => places.find(p => p.googlePlaceID === g.googlePlaceID) || g)
    .filter(p => !p.placeID || !skipIds.has(p.placeID));
};

const EMOJI = { Coffee: "☕", Restaurants: "🍽️", Brunch: "🥞", Nightlife: "🌙", Shopping: "🛍️", Outdoors: "🌳", Entertainment: "🎭" };
const fmtDate = d => { try { return new Date(String(d).slice(0, 10) + "T00:00").toLocaleDateString("en-US", { month: "short", day: "numeric" }); } catch { return ""; } };
const interleave = (a, b) => { const out = []; for (let i = 0; i < Math.max(a.length, b.length); i++) { if (a[i]) out.push(a[i]); if (b[i]) out.push(b[i]); } return out; };
const MenuCtx = createContext(() => {});

// Real photo when we have one (Google photo name or image URL); otherwise a colored tile with an icon.
function Thumb({ p, className = "img" }) {
  const [bad, setBad] = useState(false);
  const raw = p.imageURL || p.photoName;
  const src = !bad && raw && (raw.startsWith("places/") ? photoURL(raw) : raw);
  const hue = [...p.name].reduce((a, c) => a + c.charCodeAt(0), 0) % 360;
  const tile = src ? undefined : { background: `linear-gradient(135deg, hsl(${hue} 70% 82%), hsl(${(hue + 50) % 360} 70% 88%))` };
  return (
    <div className={className} style={tile}>
      {src ? <img src={src} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setBad(true)} />
           : (EMOJI[p.category] || (p.eventDate ? "🎟️" : "📍"))}
    </div>
  );
}

function PlaceCard({ p, saved, onFav, onOpen, chip, chipClass }) {
  return (
    <div className="card" onClick={() => onOpen(p)}>
      <Thumb p={p} />
      {chip && <span className={"chip " + (chipClass || "")}>{chip}</span>}
      <button className={"heart" + (saved ? " on" : "")} aria-pressed={saved}
        aria-label={`Favorite ${p.name}`} onClick={e => { e.stopPropagation(); onFav(p); }}>♥</button>
      <b>{p.name}</b>
      <small>{[p.address, p.category].filter(Boolean).join(" • ")}</small>
    </div>
  );
}

function EventCard({ e }) {
  return (
    <a className="card" href={e.sourceURL || undefined} target="_blank" rel="noopener noreferrer">
      <Thumb p={e} />
      {e.eventDate && <span className="chip">{fmtDate(e.eventDate)}</span>}
      <b>{e.name}</b>
      <small>{[e.address, e.category].filter(Boolean).join(" • ") || e.sourceName}</small>
    </a>
  );
}

function Header({ title, left, right }) {
  const toggleMenu = useContext(MenuCtx);
  return (
    <header>
      {left || <button className="ib" aria-label="Menu" onClick={toggleMenu}>☰</button>}
      <h1>{title}</h1>
      {right || <span className="ib-gap" />}
    </header>
  );
}

export default function App() {
  const [screen, setScreen] = useState("welcome");
  const [events, setEvents] = useState([]);
  const [places, setPlaces] = useState([]);
  const [favs, setFavs] = useState(new Set());
  const [userID, setUserID] = useState(get("userID"));
  const [toast, setToast] = useState("");
  const [modal, setModal] = useState(false);
  const [route, setRoute] = useState(null);
  const [sheet, setSheet] = useState(null);
  const [menu, setMenu] = useState(false);
  const [openings, setOpenings] = useState([]);
  const [installEvt, setInstallEvt] = useState(null);

  const say = msg => { setToast(msg); setTimeout(() => setToast(""), 2600); };

  useEffect(() => {
    api("/openings/").then(setOpenings).catch(() => {});
    Promise.all([api("/events/?limit=60"), api("/places/?limit=200")])
      .then(([e, p]) => { setEvents(e.filter(x => x.category !== "Local News")); setPlaces(p.filter(notExample)); })
      .catch(() => say("Can’t reach the API at localhost:8000. Is uvicorn running?"));
    const h = e => { e.preventDefault(); setInstallEvt(e); };
    window.addEventListener("beforeinstallprompt", h);
    return () => window.removeEventListener("beforeinstallprompt", h);
  }, []);

  useEffect(() => {
    if (!userID) return setFavs(new Set());
    api(`/users/${userID}/favorites`).then(r => setFavs(new Set(r.map(p => p.placeID)))).catch(() => {});
  }, [userID]);

  const install = async () => { installEvt.prompt(); await installEvt.userChoice; setInstallEvt(null); };

  async function savePlace(g) {
    const hit = places.find(p => p.googlePlaceID && p.googlePlaceID === g.googlePlaceID);
    if (hit) return hit;
    try {
      const r = await api("/places/", { method: "POST", body: g });
      const p = { ...g, placeID: r.placeID };
      setPlaces(prev => [...new Map([...prev, p].map(x => [x.placeID, x])).values()]);
      say("Saved to myCity");
      return p;
    } catch (e) { say(e.message); }
  }

  async function toggleFav(p) {
    if (!userID) { setModal(true); return say("Sign up to save favorites"); }
    const place = p.placeID ? p : await savePlace(p);
    if (!place) return;
    if (sheet?.googlePlaceID && sheet.googlePlaceID === place.googlePlaceID) setSheet(place);
    const id = place.placeID, on = favs.has(id);
    try {
      await api(`/users/${userID}/favorites/${id}`, { method: on ? "DELETE" : "POST" });
      setFavs(prev => { const n = new Set(prev); on ? n.delete(id) : n.add(id); return n; });
    } catch (e) { say(e.message); }
  }

  function openPlace(p) {
    set("recents", [p.placeID, ...get("recents", []).filter(x => x !== p.placeID)].slice(0, 6));
    setSheet(p);
  }

  const shared = { places, favs, onFav: toggleFav, onOpen: openPlace, onSave: savePlace, say };
  const go = s => { setScreen(s); window.scrollTo(0, 0); };
  const profile = <button className="ib" aria-label="Account" onClick={() => setModal(true)}>👤</button>;

  return (
    <MenuCtx.Provider value={() => setMenu(m => !m)}>
    <div id="app">
      {screen === "welcome" && <Welcome onGo={() => go("home")} canInstall={!!installEvt} onInstall={install} />}
      {screen === "home" && <Home {...shared} events={events} openings={openings} right={profile} onViewAll={() => go("search")} />}
      {screen === "search" && <Search {...shared} setPlaces={setPlaces} say={say} />}
      {screen === "plan" && <Plan {...shared} userID={userID} say={say} onRoute={r => { setRoute(r); go("route"); }} onHome={() => go("home")} />}
      {screen === "route" && route && <Route route={route} onBack={() => go("plan")} />}
      {screen === "saved" && <Saved {...shared} right={profile} />}

      {screen !== "welcome" && (
        <nav aria-label="Main">
          {NAV.map(([id, icon, label]) => (
            <button key={id} className={screen === id ? "on" : ""} aria-label={label} onClick={() => go(id)}>{icon}</button>
          ))}
        </nav>
      )}
      {modal && <Account userID={userID} onClose={() => setModal(false)}
        onDone={(id, name) => { setUserID(id); set("userID", id); setModal(false); say("Welcome, " + name); }} />}
      {sheet && <PlaceSheet p={sheet} saved={favs.has(sheet.placeID)} onFav={toggleFav} onClose={() => setSheet(null)} />}
      {menu && (
        <div className="menu" onClick={() => setMenu(false)}>
          <div className="menu-list" role="menu" onClick={e => e.stopPropagation()}>
            {NAV.map(([id, , label]) => <button key={id} role="menuitem" onClick={() => { go(id); setMenu(false); }}>{label}</button>)}
            <button role="menuitem" onClick={() => { setModal(true); setMenu(false); }}>Account</button>
            {installEvt && <button role="menuitem" onClick={() => { install(); setMenu(false); }}>Install app</button>}
          </div>
        </div>
      )}
      {toast && <div className="toast" role="status">{toast}</div>}
    </div>
    </MenuCtx.Provider>
  );
}

function Welcome({ onGo, canInstall, onInstall }) {
  return (
    <section className="screen welcome">
      <div className="hero">
        <img src="/skyline.jpg" alt="Charlotte skyline at sunset seen from a park" />
      </div>
      <div className="txt">
        <img className="logo-mark" src="/logo-mark.png" alt="myCity logo" />
        <h1>Welcome to<br />myCity!</h1>
        <p>Find out about all the best spots in Charlotte, make itineraries, view optimal routes, and more!</p>
        <button className="btn" onClick={onGo}>Let’s Go! →</button>
        {canInstall && <button className="btn ghost" onClick={onInstall}>Install app</button>}
      </div>
    </section>
  );
}

const openLabel = o => {
  if (o.status === "new") return o.openDate ? `Opened ${fmtDate(o.openDate)}` : "Just opened";
  if (o.openDate) {
    const d = new Date(String(o.openDate).slice(0, 10) + "T00:00");
    const sameYear = d.getFullYear() === new Date().getFullYear();
    return "Opens " + d.toLocaleDateString("en-US", sameYear ? { month: "short", day: "numeric" } : { month: "short", year: "numeric" });
  }
  return o.openNote ? `Opens ${o.openNote}` : "Coming soon";
};

function Home({ events, places, openings, favs, onFav, onOpen, say, right, onViewAll }) {
  const [tab, setTab] = useState("new");
  const [found, setFound] = useState({});
  const [loading, setLoading] = useState(false);
  const t = TABS.find(x => x.id === tab);
  const openNames = new Set(openings.map(o => o.name.toLowerCase()));
  const mine = tab === "pop" || tab === "soon" ? [] : t.cats ? places.filter(p => t.cats.includes(p.category) && (tab !== "new" || !openNames.has(p.name.toLowerCase()))) : places;
  const evs = tab === "food" || tab === "soon" ? [] : t.events ? events.filter(e => t.events.test(`${e.category} ${e.name}`)) : events;
  const extra = resolve(found[t.query] || [], places, mine).filter(p => tab !== "new" || !openNames.has(p.name.toLowerCase()));

  // an opening that is also a saved place shares its heart / sheet with that place
  const asPlace = o => {
    const hit = places.find(p => (o.googlePlaceID && p.googlePlaceID === o.googlePlaceID) || p.name.toLowerCase() === o.name.toLowerCase());
    return hit ? { ...o, placeID: hit.placeID } : o;
  };
  const fresh = openings.filter(o => o.status === "new").map(o => ({ k: "o", o: asPlace(o) }));
  const soon = openings.filter(o => o.status === "coming_soon").map(o => ({ k: "o", o: asPlace(o) }));

  useEffect(() => {
    if (!t.query || mine.length >= 6 || found[t.query]) return;
    setLoading(true);
    googleSearch(t.query + " in Charlotte NC")
      .then(r => setFound(f => ({ ...f, [t.query]: r })))
      .catch(e => { say("Google search failed: " + e.message); setFound(f => ({ ...f, [t.query]: [] })); })
      .finally(() => setLoading(false));
  }, [tab, mine.length]);

  const placeItems = [...mine, ...extra].map(p => ({ k: "p", p }));
  const eventItems = evs.map(e => ({ k: "e", e }));
  const sections = tab === "new"
    ? [fresh.length && { title: "Just opened", items: fresh }, { title: "Events & Eats", link: true, items: interleave(eventItems, placeItems) }].filter(Boolean)
    : tab === "soon" ? [{ title: "Coming soon", items: soon }]
    : [{ title: t.label, items: [...eventItems, ...placeItems] }];
  const total = sections.reduce((n, x) => n + x.items.length, 0);

  const render = it => it.k === "e" ? <EventCard key={"e" + it.e.eventID} e={it.e} />
    : it.k === "o" ? <PlaceCard key={"o" + it.o.openingID} p={it.o} saved={favs.has(it.o.placeID)} onFav={onFav} onOpen={onOpen}
        chip={openLabel(it.o)} chipClass={it.o.status === "new" ? "new" : "soon"} />
    : <PlaceCard key={it.p.placeID || it.p.googlePlaceID} p={it.p} saved={favs.has(it.p.placeID)} onFav={onFav} onOpen={onOpen} />;

  return (
    <section className="screen">
      <Header title="What to do in myCity?" right={right} />
      <div className="tabs">{TABS.map(x => <button key={x.id} className={x.id === tab ? "on" : ""} onClick={() => setTab(x.id)}>{x.label}</button>)}</div>
      {sections.map(sec => (
        <div key={sec.title}>
          <h2>{sec.title} {sec.link && <button className="link" onClick={onViewAll}>View All</button>}</h2>
          <div className="grid">{sec.items.slice(0, 40).map(render)}</div>
        </div>
      ))}
      {loading && <p className="empty">Finding places in Charlotte…</p>}
      {!loading && !total && <p className="empty">{tab === "soon" ? "No openings announced yet." : "Nothing here yet."}</p>}
    </section>
  );
}

function Search({ places, setPlaces, favs, onFav, onOpen, say }) {
  const [q, setQ] = useState("");
  const [active, setActive] = useState(null); // { label, webQuery }
  const [list, setList] = useState(null);
  const [web, setWeb] = useState(null);
  const [busy, setBusy] = useState(false);
  const [cats, setCats] = useState([]);
  const [recent, setRecent] = useState(get("searches", []));

  useEffect(() => { api("/categories").then(r => setCats(r.map(c => c.categoryName))).catch(() => {}); }, []);
  const merge = r => setPlaces(prev => [...new Map([...prev, ...r].map(p => [p.placeID, p])).values()]);

  async function findWeb(text) {
    setBusy(true);
    try { setWeb(await googleSearch(/charlotte/i.test(text) ? text : text + " Charlotte NC")); }
    catch (e) { say("Google search failed: " + e.message); setWeb([]); }
    finally { setBusy(false); }
  }

  async function load(label, params, webQuery) {
    setActive({ label, webQuery }); setWeb(null); setList(null);
    let r = [];
    try { r = (await api(`/places/?limit=100&${params}`)).filter(notExample); merge(r); } catch (e) { say(e.message); }
    setList(r);
    if (r.length < 3) findWeb(webQuery); // too few saved places: ask Google automatically
  }
  const clear = () => { setQ(""); setActive(null); setList(null); setWeb(null); };
  const remember = () => {
    if (!q.trim()) return;
    const s = [q.trim(), ...recent.filter(x => x !== q.trim())].slice(0, 4);
    setRecent(s); set("searches", s);
  };

  useEffect(() => {
    if (!q.trim()) return;
    const t = setTimeout(() => load(`“${q.trim()}”`, `search=${encodeURIComponent(q.trim())}`, q.trim()), 350);
    return () => clearTimeout(t);
  }, [q]);

  const pickCategory = c => { setQ(""); load(c, `category=${encodeURIComponent(c)}`, `${c} in Charlotte`); };
  const pickArea = a => { setQ(""); load(a, `search=${encodeURIComponent(a)}`, `${a} Charlotte NC`); };

  const allCats = [...new Set([...cats, ...places.map(p => p.category).filter(Boolean)])];
  const extra = resolve(web || [], places, list || []);
  const card = p => <PlaceCard key={p.placeID || p.googlePlaceID} p={p} saved={favs.has(p.placeID)} onFav={onFav} onOpen={onOpen} />;
  return (
    <section className="screen">
      <Header title="Search" />
      <form onSubmit={e => { e.preventDefault(); remember(); }}>
        <input type="search" aria-label="Search" placeholder="Try “matcha” or “South End”" value={q}
          onChange={e => { setQ(e.target.value); if (!e.target.value.trim()) clear(); }} />
      </form>
      {active ? (
        <>
          <h2>{active.label} <button className="link" onClick={clear}>Clear</button></h2>
          <small className="mut">{list ? `${list.length} saved in myCity` : "Searching…"}</small>
          <div className="grid top">{(list || []).map(card)}</div>
          {busy && <p className="empty">Searching Google Places…</p>}
          {extra.length > 0 && <><h2>More in Charlotte</h2><div className="grid">{extra.map(card)}</div></>}
          {list && !busy && !list.length && !extra.length && <p className="empty">No results. Try a different word.</p>}
          {list && !busy && !web && <button className="btn block ghost" onClick={() => findWeb(active.webQuery)}>Find more in Charlotte</button>}
        </>
      ) : (
        <>
          <h2>Categories</h2>
          <div className="tabs">{allCats.map(c => <button key={c} onClick={() => pickCategory(c)}>{c}</button>)}</div>
          <h2>Neighborhoods</h2>
          <div className="grid">{AREAS.map(a => (
            <div key={a} className="card" onClick={() => pickArea(a)}><Thumb p={{ name: a, imageURL: `/neighborhoods/${a.toLowerCase().replace(/\s+/g, "-")}.jpg` }} /><b>{a}</b></div>
          ))}</div>
          <h2>Recent Searches</h2>
          {recent.length ? recent.map(s => <div key={s} className="sr" onClick={() => setQ(s)}>{s}</div>) : <p className="empty">Your searches will show here.</p>}
        </>
      )}
    </section>
  );
}

function PlaceSheet({ p, saved, onFav, onClose }) {
  return (
    <div className="modal sheet-wrap" onClick={onClose}>
      <div className="sheet bottom" role="dialog" aria-label={p.name} onClick={e => e.stopPropagation()}>
        <Thumb p={p} className="img tall" />
        <h2 className="tight">{p.name}</h2>
        <small className="mut">{[p.address, p.category].filter(Boolean).join(" • ")}</small>
        {p.description && <p className="desc">{p.description}</p>}
        {p.photoName && <p className="credit">Photo: Google</p>}
        <div className="row">
          <button className="btn grow" onClick={() => onFav(p)}>{saved ? "♥ Saved" : "♡ Save"}</button>
          <a className="btn ghost grow" href={mapsSearch(p)} target="_blank" rel="noopener noreferrer">Directions</a>
          <button className="btn ghost" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  );
}

const OCCASIONS = {
  "Errands": ["Coffee", "Shopping"], "Night out": ["Restaurants", "Nightlife"],
  "Girls’ day": ["Brunch", "Shopping", "Coffee"], "Date": ["Restaurants", "Nightlife"],
  "Family": ["Outdoors", "Entertainment", "Restaurants"],
};

function Sel({ id, label, value, onChange, children }) {
  return (<><label htmlFor={id}>{label}</label><select id={id} value={value} onChange={onChange}>{children}</select></>);
}

function Plan({ places, userID, say, onRoute, onHome }) {
  const [f, setF] = useState({ name: "", act: "", dest: "", area: "", budget: "", occ: "Girls’ day" });
  const [its, setIts] = useState([]);
  const [cats, setCats] = useState([]);
  const [busy, setBusy] = useState(false);
  const inArea = p => !f.area || (p.address || "").toLowerCase().includes(f.area.toLowerCase());
  const allCats = [...new Set([...cats, ...places.map(p => p.category).filter(Boolean)])];
  const options = places.filter(p => (!f.act || p.category === f.act) && inArea(p));
  const upd = k => e => { const v = e.target.value; setF(prev => ({ ...prev, [k]: v, ...(k === "act" || k === "area" ? { dest: "" } : {}) })); };

  useEffect(() => { api("/categories").then(r => setCats(r.map(c => c.categoryName))).catch(() => {}); }, []);
  useEffect(() => {
    if (userID) api(`/users/${userID}/itineraries`).then(setIts).catch(() => {});
  }, [userID]);

  async function build() {
    setBusy(true);
    try {
      const name = f.name.trim() || `${f.occ} itinerary`;
      const first = places.find(p => String(p.placeID) === f.dest);
      const want = f.act ? [f.act, f.act, f.act] : [...OCCASIONS[f.occ], ...OCCASIONS[f.occ]].slice(0, 3);
      const maxPrice = f.budget.length || 4, cache = {};
      const stops = first ? [first] : [], used = new Set(stops.map(p => p.name));
      for (const cat of want) {
        if (stops.length >= 3) break;
        let pick = places.find(p => p.category === cat && inArea(p) && !used.has(p.name));
        if (!pick) { // nothing saved matches: ask Google for it
          const q = `${cat} ${f.area} Charlotte NC`.replace(/\s+/g, " ");
          cache[q] = cache[q] || await googleSearch(q);
          pick = cache[q].find(g => !used.has(g.name) && (!g.price || g.price <= maxPrice));
        }
        if (pick) { stops.push(pick); used.add(pick.name); }
      }
      if (!stops.length) return say("Couldn’t find places for that. Try different choices.");
      if (userID) {
        const description = `Occasion: ${f.occ}. Stops: ${stops.map(s => s.name).join(" → ")}.${f.budget ? ` Budget ${f.budget}.` : ""}`;
        const r = await api("/itineraries", { method: "POST", body: { user_id: userID, name, description } });
        setIts(prev => [{ itineraryID: r.itinerary_id, name, description }, ...prev]);
        say("Itinerary saved");
      } else say("Sign up to save itineraries");
      onRoute({ name, stops });
    } catch (e) { say(e.message); }
    finally { setBusy(false); }
  }

  return (
    <section className="screen">
      <Header title="Create Itinerary" right={<button className="ib" aria-label="Home" onClick={onHome}>⌂</button>} />
      <label htmlFor="name">Itinerary name</label>
      <input id="name" placeholder="Girls’ Day Out" value={f.name} onChange={upd("name")} />
      <Sel id="act" label="What would you like to do?" value={f.act} onChange={upd("act")}>
        <option value="">Anything (based on occasion)</option>{allCats.map(c => <option key={c} value={c}>{c}</option>)}</Sel>
      <Sel id="area" label="What area would you prefer to be in?" value={f.area} onChange={upd("area")}>
        <option value="">Any area</option>{AREAS.map(a => <option key={a} value={a}>{a}</option>)}</Sel>
      <Sel id="dest" label="Where would you like to start? (optional)" value={f.dest} onChange={upd("dest")}>
        <option value="">Surprise me</option>{options.map(p => <option key={p.placeID} value={p.placeID}>{p.name}</option>)}</Sel>
      <Sel id="budget" label="Budget (optional)" value={f.budget} onChange={upd("budget")}>
        <option value="">No budget</option><option value="$">$</option><option value="$$">$$</option><option value="$$$">$$$</option></Sel>
      <Sel id="occ" label="Occasion" value={f.occ} onChange={upd("occ")}>
        {Object.keys(OCCASIONS).map(o => <option key={o} value={o}>{o}</option>)}</Sel>
      <button className="btn block" onClick={build} disabled={busy}>{busy ? "Finding stops…" : "Create itinerary"}</button>
      <h2>Your itineraries</h2>
      {!userID ? <p className="empty">Sign up to keep your itineraries.</p> : its.length ? its.map(i => (
        <div className="sr col" key={i.itineraryID}>{i.name}<small>{i.description}</small></div>
      )) : <p className="empty">Nothing yet. Create your first one above.</p>}
    </section>
  );
}

function Route({ route, onBack }) {
  const { name, stops } = route;
  const pts = stops.map((_, i) => [50 + i * (260 / Math.max(stops.length - 1, 1)), i % 2 ? 50 : 100]);
  return (
    <section className="screen">
      <Header title={name} left={<button className="ib" aria-label="Back" onClick={onBack}>‹</button>} />
      <h2 className="tight">Your Route</h2>
      <small className="mut">{stops.length} stops</small>
      <svg className="map" viewBox="0 0 360 150" role="img" aria-label="Route preview">
        <polyline points={pts.map(p => p.join(",")).join(" ")} fill="none" stroke="#8fa8f5" strokeWidth="2.5" strokeDasharray="5 4" />
        {pts.map((p, i) => (<g key={i}><circle cx={p[0]} cy={p[1]} r="13" fill="#b7c6f8" />
          <text x={p[0]} y={p[1] + 4} textAnchor="middle" fill="#fff" fontSize="12" fontWeight="700">{i + 1}</text></g>))}
      </svg>
      <ol className="stops">{stops.map((s, i) => (
        <li key={s.placeID || s.googlePlaceID || i}><span className="num">{i + 1}</span><Thumb p={s} className="img mini" /><div><b>{s.name}</b><small>{[s.address, s.category].filter(Boolean).join(" • ")}</small></div></li>
      ))}</ol>
      <a className="btn block" href={mapsRoute(stops)} target="_blank" rel="noopener noreferrer">▷ Start Route</a>
      <p className="fine">Illustrative route. Start Route opens directions in Google Maps.</p>
    </section>
  );
}

function Saved({ places, favs, onFav, onOpen, right }) {
  const saved = places.filter(p => favs.has(p.placeID));
  const recents = get("recents", []).map(id => places.find(p => p.placeID === id)).filter(Boolean);
  return (
    <section className="screen">
      <Header title="Favorites & Recents" right={right} />
      <h2>Favorites <small>{saved.length} saved</small></h2>
      <div className="grid">
        {saved.map(p => <PlaceCard key={p.placeID} p={p} saved onFav={onFav} onOpen={onOpen} />)}
        {!saved.length && <p className="empty">Tap ♥ on any place to save it here.</p>}
      </div>
      <h2>Recents <small>{recents.length} viewed</small></h2>
      {recents.length ? recents.map(p => <div key={p.placeID} className="sr" onClick={() => onOpen(p)}>{p.name}<small>{p.address}</small></div>)
        : <p className="empty">Places you open will show up here.</p>}
    </section>
  );
}

function Account({ userID, onClose, onDone }) {
  const [f, setF] = useState({ name: "", email: "", password: "" });
  const [msg, setMsg] = useState(userID ? `Signed in as user #${userID}. Signing up again creates a new account.` : "");
  async function submit(e) {
    e.preventDefault();
    try {
      const r = await api("/users/register", { method: "POST", body: f });
      onDone(r.userID, f.name);
    } catch (err) { setMsg(err.message); }
  }
  return (
    <div className="modal" onClick={onClose}>
      <form className="sheet" onClick={e => e.stopPropagation()} onSubmit={submit}>
        <h2 className="tight">Create your account</h2>
        {["name", "email", "password"].map(k => (<div key={k}><label htmlFor={"u" + k}>{k[0].toUpperCase() + k.slice(1)}</label>
          <input id={"u" + k} type={k === "name" ? "text" : k} required value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} /></div>))}
        <p className="mut note">{msg}</p>
        <div className="row"><button className="btn grow" type="submit">Sign up</button><button className="btn ghost" type="button" onClick={onClose}>Close</button></div>
      </form>
    </div>
  );
}
