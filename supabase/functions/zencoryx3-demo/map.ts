/* Generated from relay/api/dk_event_map.json — do not edit by hand. */
export const DK_EVENT_MAP = {
  "_comment": "Curated mapping between Kalshi demo game-winner events and DraftKings event pages. Every row requires BOTH sides observed in a capture this session: the Kalshi event ticker from GET /trade-api/v2/events and the DK event URL from a DraftKings league or week page. Rows missing either side are omitted rather than inferred.",
  "built_at": "2026-12-17T04:10:00Z",
  "built_by": "arena-561458a0",
  "sources": [
    "https://external-api.demo.kalshi.co/trade-api/v2/events?series_ticker=KXNFLGAME&status=open&limit=50",
    "https://external-api.demo.kalshi.co/trade-api/v2/events?series_ticker=KXNBAGAME&status=open&limit=50",
    "https://sportsbook.draftkings.com/leagues/football/nfl",
    "https://sportsbook.draftkings.com/leagues/basketball/nba",
    "https://sportsbook.draftkings.com/page/nfl-odds-week-15"
  ],
  "rows": [
    {"league": "NFL", "date": "2026-12-19", "kalshi_event": "KXNFLGAME-26DEC19SEAPHI", "dk_event_id": "34118079", "dk_slug": "sea-seahawks-%40-phi-eagles", "away": "SEA", "home": "PHI", "dk_away_anchor": "SEA Seahawks", "dk_home_anchor": "PHI Eagles", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "leagues/football/nfl"},
    {"league": "NFL", "date": "2026-12-19", "kalshi_event": "KXNFLGAME-26DEC19CHIBUF", "dk_event_id": "34118217", "dk_slug": "chi-bears-%40-buf-bills", "away": "CHI", "home": "BUF", "dk_away_anchor": "CHI Bears", "dk_home_anchor": "BUF Bills", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "leagues/football/nfl"},
    {"league": "NFL", "date": "2026-12-20", "kalshi_event": "KXNFLGAME-26DEC20CLENYG", "dk_event_id": "34118113", "dk_slug": "cle-browns-%40-ny-giants", "away": "CLE", "home": "NYG", "dk_away_anchor": "CLE Browns", "dk_home_anchor": "NY Giants", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "leagues/football/nfl"},
    {"league": "NFL", "date": "2026-12-20", "kalshi_event": "KXNFLGAME-26DEC20CINCAR", "dk_event_id": "34118044", "dk_slug": "cin-bengals-%40-car-panthers", "away": "CIN", "home": "CAR", "dk_away_anchor": "CIN Bengals", "dk_home_anchor": "CAR Panthers", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "leagues/football/nfl"},
    {"league": "NFL", "date": "2026-12-20", "kalshi_event": "KXNFLGAME-26DEC20MIAGB", "dk_event_id": "34118190", "dk_slug": "mia-dolphins-%40-gb-packers", "away": "MIA", "home": "GB", "dk_away_anchor": "MIA Dolphins", "dk_home_anchor": "GB Packers", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "leagues/football/nfl"},
    {"league": "NFL", "date": "2026-12-20", "kalshi_event": "KXNFLGAME-26DEC20ATLWAS", "dk_event_id": "34118056", "dk_slug": "atl-falcons-%40-was-commanders", "away": "ATL", "home": "WAS", "dk_away_anchor": "ATL Falcons", "dk_home_anchor": "WAS Commanders", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "leagues/football/nfl"},
    {"league": "NFL", "date": "2026-12-20", "kalshi_event": "KXNFLGAME-26DEC20NOTB", "dk_event_id": "34118138", "dk_slug": "no-saints-%40-tb-buccaneers", "away": "NO", "home": "TB", "dk_away_anchor": "NO Saints", "dk_home_anchor": "TB Buccaneers", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "leagues/football/nfl"},
    {"league": "NFL", "date": "2026-12-20", "kalshi_event": "KXNFLGAME-26DEC20JACHOU", "dk_event_id": "34118015", "dk_slug": "jax-jaguars-%40-hou-texans", "away": "JAX", "home": "HOU", "dk_away_anchor": "JAX Jaguars", "dk_home_anchor": "HOU Texans", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "leagues/football/nfl"},
    {"league": "NFL", "date": "2026-12-20", "kalshi_event": "KXNFLGAME-26DEC20BALPIT", "dk_event_id": "34118049", "dk_slug": "bal-ravens-%40-pit-steelers", "away": "BAL", "home": "PIT", "dk_away_anchor": "BAL Ravens", "dk_home_anchor": "PIT Steelers", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "page/nfl-odds-week-15"},
    {"league": "NFL", "date": "2026-12-20", "kalshi_event": "KXNFLGAME-26DEC20NYJARI", "dk_event_id": "34118127", "dk_slug": "ny-jets-%40-ari-cardinals", "away": "NYJ", "home": "ARI", "dk_away_anchor": "NY Jets", "dk_home_anchor": "ARI Cardinals", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "page/nfl-odds-week-15"},
    {"league": "NFL", "date": "2026-12-20", "kalshi_event": "KXNFLGAME-26DEC20DALLAR", "dk_event_id": "34118085", "dk_slug": "dal-cowboys-%40-la-rams", "away": "DAL", "home": "LAR", "dk_away_anchor": "DAL Cowboys", "dk_home_anchor": "LA Rams", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "page/nfl-odds-week-15"},
    {"league": "NFL", "date": "2026-12-20", "kalshi_event": "KXNFLGAME-26DEC20DENLV", "dk_event_id": "34118240", "dk_slug": "den-broncos-%40-lv-raiders", "away": "DEN", "home": "LV", "dk_away_anchor": "DEN Broncos", "dk_home_anchor": "LV Raiders", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "page/nfl-odds-week-15"},
    {"league": "NFL", "date": "2026-12-20", "kalshi_event": "KXNFLGAME-26DEC20DETMIN", "dk_event_id": "34118146", "dk_slug": "det-lions-%40-min-vikings", "away": "DET", "home": "MIN", "dk_away_anchor": "DET Lions", "dk_home_anchor": "MIN Vikings", "kalshi_source": "events?series_ticker=KXNFLGAME", "dk_source": "page/nfl-odds-week-15"},
    {"league": "NBA", "date": "2026-12-16", "kalshi_event": "KXNBAGAME-26DEC16NYKNOP", "dk_event_id": "35194791", "dk_slug": "ny-knicks-%40-no-pelicans", "away": "NYK", "home": "NOP", "dk_away_anchor": "NY Knicks", "dk_home_anchor": "NO Pelicans", "kalshi_source": "events?series_ticker=KXNBAGAME", "dk_source": "leagues/basketball/nba"},
    {"league": "NBA", "date": "2026-12-16", "kalshi_event": "KXNBAGAME-26DEC16MILHOU", "dk_event_id": "35194793", "dk_slug": "mil-bucks-%40-hou-rockets", "away": "MIL", "home": "HOU", "dk_away_anchor": "MIL Bucks", "dk_home_anchor": "HOU Rockets", "kalshi_source": "events?series_ticker=KXNBAGAME", "dk_source": "leagues/basketball/nba"},
    {"league": "NBA", "date": "2026-12-16", "kalshi_event": "KXNBAGAME-26DEC16LALMIN", "dk_event_id": "35194794", "dk_slug": "la-lakers-%40-min-timberwolves", "away": "LAL", "home": "MIN", "dk_away_anchor": "LA Lakers", "dk_home_anchor": "MIN Timberwolves", "kalshi_source": "events?series_ticker=KXNBAGAME", "dk_source": "leagues/basketball/nba"}
  ],
  "gaps_logged": [
    "Kalshi has Dec 16 games (DAL-BKN, SAS-TOR, MIA-MEM, SAC-OKC, UTA-CHI) whose DK event ids were not observed this session; omitted.",
    "DK lists Dec 17 games (DAL-PHI 35200572, ATL-DEN 35200573) but Kalshi had no Dec 17 KXNBAGAME events observed; omitted.",
    "Kalshi IND-TEN (Dec 20) was observed but its DK event id was not in the captured league page chunk; omitted.",
    "Kalshi NE-KC (Dec 21) DK page 34118257 was observed but the Kalshi event ticker was not observed; omitted.",
    "NBA Dec 18+ games exist on Kalshi but DK had not listed them at capture time."
  ]
};
