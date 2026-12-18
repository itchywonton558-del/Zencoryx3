/* Zencoryx3 XVENUE_ML_v1 demo relay — Supabase Edge Function (Deno).
 *
 * Same contract as relay/api/demo.js (Vercel port):
 *   GET  ?action=health | markets | events | market | orderbook
 *   POST ?action=execute  body {dry_run, max}   (auth: x-relay-token/Bearer iff XV3_RELAY_TOKEN set)
 *   GET  ?action=balance|positions|orders|fills|settlements  (auth: x-relay-token/Bearer)
 *
 * Pre-registration: strategies/demo_lab/xvenue_ml_v1.json
 *   sha256 5c65dcd5bd8892eb7b25776188a81bf3bb98308af3e0862aed9a257d6ea345e1 (FROZEN)
 * Official signing: https://docs.kalshi.com/getting_started/api_keys
 * Official fees:    https://kalshi.com/docs/kalshi-fee-schedule.pdf
 * Secrets (namespaced to avoid collisions with other sessions' functions):
 *   XV3_KALSHI_KEY_ID, XV3_KALSHI_PRIVATE_KEY, XV3_KALSHI_BASE_URL,
 *   XV3_ENABLE_DEMO_TRADES, XV3_RELAY_TOKEN
 *
 * Source of truth: repo supabase/functions/zencoryx3-demo/index.ts (deployed via connector).
 */
const DK_EVENT_MAP = {
  "_comment": "Curated mapping between Kalshi demo game-winner events and DraftKings event pages. Every row requires BOTH sides observed in a capture this session: the Kalshi event ticker from GET /trade-api/v2/events and the DK event URL from a DraftKings league or week page. Rows missing either side are omitted rather than inferred.",
  "built_at": "2026-12-17T17:50:00Z",
  "built_by": "arena-561458a0 + arena-06b99bf5 (dk_map_pair.py) + arena-bd3765a1 (35 NCAAF rows, both sides observed 2026-12-17)",
  "sources": [
    "https://external-api.demo.kalshi.co/trade-api/v2/events?series_ticker=KXNFLGAME&status=open&limit=50",
    "https://external-api.demo.kalshi.co/trade-api/v2/events?series_ticker=KXNBAGAME&status=open&limit=50",
    "https://sportsbook.draftkings.com/leagues/football/nfl",
    "https://sportsbook.draftkings.com/leagues/basketball/nba",
    "https://sportsbook.draftkings.com/page/nfl-odds-week-15",
    "https://external-api.demo.kalshi.co/trade-api/v2/events?series_ticker=KXNCAAFGAME&status=open&limit=50",
    "https://sportsbook.draftkings.com/leagues/football/ncaaf",
    "https://sportsbook.draftkings.com/leagues/football/ncaaf?nav_1=fcs"
  ],
  "rows": [
    {
      "league": "NFL",
      "date": "2026-12-19",
      "kalshi_event": "KXNFLGAME-26DEC19SEAPHI",
      "dk_event_id": "34118079",
      "dk_slug": "sea-seahawks-%40-phi-eagles",
      "away": "SEA",
      "home": "PHI",
      "dk_away_anchor": "SEA Seahawks",
      "dk_home_anchor": "PHI Eagles",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "leagues/football/nfl"
    },
    {
      "league": "NFL",
      "date": "2026-12-19",
      "kalshi_event": "KXNFLGAME-26DEC19CHIBUF",
      "dk_event_id": "34118217",
      "dk_slug": "chi-bears-%40-buf-bills",
      "away": "CHI",
      "home": "BUF",
      "dk_away_anchor": "CHI Bears",
      "dk_home_anchor": "BUF Bills",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "leagues/football/nfl"
    },
    {
      "league": "NFL",
      "date": "2026-12-20",
      "kalshi_event": "KXNFLGAME-26DEC20CLENYG",
      "dk_event_id": "34118113",
      "dk_slug": "cle-browns-%40-ny-giants",
      "away": "CLE",
      "home": "NYG",
      "dk_away_anchor": "CLE Browns",
      "dk_home_anchor": "NY Giants",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "leagues/football/nfl"
    },
    {
      "league": "NFL",
      "date": "2026-12-20",
      "kalshi_event": "KXNFLGAME-26DEC20CINCAR",
      "dk_event_id": "34118044",
      "dk_slug": "cin-bengals-%40-car-panthers",
      "away": "CIN",
      "home": "CAR",
      "dk_away_anchor": "CIN Bengals",
      "dk_home_anchor": "CAR Panthers",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "leagues/football/nfl"
    },
    {
      "league": "NFL",
      "date": "2026-12-20",
      "kalshi_event": "KXNFLGAME-26DEC20MIAGB",
      "dk_event_id": "34118190",
      "dk_slug": "mia-dolphins-%40-gb-packers",
      "away": "MIA",
      "home": "GB",
      "dk_away_anchor": "MIA Dolphins",
      "dk_home_anchor": "GB Packers",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "leagues/football/nfl"
    },
    {
      "league": "NFL",
      "date": "2026-12-20",
      "kalshi_event": "KXNFLGAME-26DEC20ATLWAS",
      "dk_event_id": "34118056",
      "dk_slug": "atl-falcons-%40-was-commanders",
      "away": "ATL",
      "home": "WAS",
      "dk_away_anchor": "ATL Falcons",
      "dk_home_anchor": "WAS Commanders",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "leagues/football/nfl"
    },
    {
      "league": "NFL",
      "date": "2026-12-20",
      "kalshi_event": "KXNFLGAME-26DEC20NOTB",
      "dk_event_id": "34118138",
      "dk_slug": "no-saints-%40-tb-buccaneers",
      "away": "NO",
      "home": "TB",
      "dk_away_anchor": "NO Saints",
      "dk_home_anchor": "TB Buccaneers",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "leagues/football/nfl"
    },
    {
      "league": "NFL",
      "date": "2026-12-20",
      "kalshi_event": "KXNFLGAME-26DEC20JACHOU",
      "dk_event_id": "34118015",
      "dk_slug": "jax-jaguars-%40-hou-texans",
      "away": "JAX",
      "home": "HOU",
      "dk_away_anchor": "JAX Jaguars",
      "dk_home_anchor": "HOU Texans",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "leagues/football/nfl"
    },
    {
      "league": "NFL",
      "date": "2026-12-20",
      "kalshi_event": "KXNFLGAME-26DEC20BALPIT",
      "dk_event_id": "34118049",
      "dk_slug": "bal-ravens-%40-pit-steelers",
      "away": "BAL",
      "home": "PIT",
      "dk_away_anchor": "BAL Ravens",
      "dk_home_anchor": "PIT Steelers",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "page/nfl-odds-week-15"
    },
    {
      "league": "NFL",
      "date": "2026-12-20",
      "kalshi_event": "KXNFLGAME-26DEC20NYJARI",
      "dk_event_id": "34118127",
      "dk_slug": "ny-jets-%40-ari-cardinals",
      "away": "NYJ",
      "home": "ARI",
      "dk_away_anchor": "NY Jets",
      "dk_home_anchor": "ARI Cardinals",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "page/nfl-odds-week-15"
    },
    {
      "league": "NFL",
      "date": "2026-12-20",
      "kalshi_event": "KXNFLGAME-26DEC20DALLAR",
      "dk_event_id": "34118085",
      "dk_slug": "dal-cowboys-%40-la-rams",
      "away": "DAL",
      "home": "LAR",
      "dk_away_anchor": "DAL Cowboys",
      "dk_home_anchor": "LA Rams",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "page/nfl-odds-week-15"
    },
    {
      "league": "NFL",
      "date": "2026-12-20",
      "kalshi_event": "KXNFLGAME-26DEC20DENLV",
      "dk_event_id": "34118240",
      "dk_slug": "den-broncos-%40-lv-raiders",
      "away": "DEN",
      "home": "LV",
      "dk_away_anchor": "DEN Broncos",
      "dk_home_anchor": "LV Raiders",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "page/nfl-odds-week-15"
    },
    {
      "league": "NFL",
      "date": "2026-12-20",
      "kalshi_event": "KXNFLGAME-26DEC20DETMIN",
      "dk_event_id": "34118146",
      "dk_slug": "det-lions-%40-min-vikings",
      "away": "DET",
      "home": "MIN",
      "dk_away_anchor": "DET Lions",
      "dk_home_anchor": "MIN Vikings",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "page/nfl-odds-week-15"
    },
    {
      "league": "NBA",
      "date": "2026-12-16",
      "kalshi_event": "KXNBAGAME-26DEC16NYKNOP",
      "dk_event_id": "35194791",
      "dk_slug": "ny-knicks-%40-no-pelicans",
      "away": "NYK",
      "home": "NOP",
      "dk_away_anchor": "NY Knicks",
      "dk_home_anchor": "NO Pelicans",
      "kalshi_source": "events?series_ticker=KXNBAGAME",
      "dk_source": "leagues/basketball/nba"
    },
    {
      "league": "NBA",
      "date": "2026-12-16",
      "kalshi_event": "KXNBAGAME-26DEC16MILHOU",
      "dk_event_id": "35194793",
      "dk_slug": "mil-bucks-%40-hou-rockets",
      "away": "MIL",
      "home": "HOU",
      "dk_away_anchor": "MIL Bucks",
      "dk_home_anchor": "HOU Rockets",
      "kalshi_source": "events?series_ticker=KXNBAGAME",
      "dk_source": "leagues/basketball/nba"
    },
    {
      "league": "NBA",
      "date": "2026-12-16",
      "kalshi_event": "KXNBAGAME-26DEC16LALMIN",
      "dk_event_id": "35194794",
      "dk_slug": "la-lakers-%40-min-timberwolves",
      "away": "LAL",
      "home": "MIN",
      "dk_away_anchor": "LA Lakers",
      "dk_home_anchor": "MIN Timberwolves",
      "kalshi_source": "events?series_ticker=KXNBAGAME",
      "dk_source": "leagues/basketball/nba"
    },
    {
      "league": "NFL",
      "date": "2026-12-20",
      "kalshi_event": "KXNFLGAME-26DEC20INDTEN",
      "dk_event_id": "34118230",
      "dk_slug": "ind-colts-%40-ten-titans",
      "away": "IND",
      "home": "TEN",
      "dk_away_anchor": "IND Colts",
      "dk_home_anchor": "TEN Titans",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "page/nfl-odds-week-15"
    },
    {
      "league": "NFL",
      "date": "2026-12-21",
      "kalshi_event": "KXNFLGAME-26DEC21NEKC",
      "dk_event_id": "34118257",
      "dk_slug": "ne-patriots-%40-kc-chiefs",
      "away": "NE",
      "home": "KC",
      "dk_away_anchor": "NE Patriots",
      "dk_home_anchor": "KC Chiefs",
      "kalshi_source": "events?series_ticker=KXNFLGAME",
      "dk_source": "page/nfl-odds-week-15"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-18",
      "kalshi_event": "KXNCAAFGAME-26DEC18CONNFAU",
      "dk_event_id": "35157460",
      "dk_slug": "uconn-%40-florida-atlantic",
      "away": "CONN",
      "home": "FAU",
      "dk_away_anchor": "UConn",
      "dk_home_anchor": "Florida Atlantic",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-18",
      "kalshi_event": "KXNCAAFGAME-26DEC18CINALA",
      "dk_event_id": "35159059",
      "dk_slug": "cincinnati-%40-alabama",
      "away": "CIN",
      "home": "ALA",
      "dk_away_anchor": "Cincinnati",
      "dk_home_anchor": "Alabama",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-18",
      "kalshi_event": "KXNCAAFGAME-26DEC18INDBYU",
      "dk_event_id": "35153368",
      "dk_slug": "indiana-%40-byu",
      "away": "IND",
      "home": "BYU",
      "dk_away_anchor": "Indiana",
      "dk_home_anchor": "BYU",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-19",
      "kalshi_event": "KXNCAAFGAME-26DEC19IOWATENN",
      "dk_event_id": "35153350",
      "dk_slug": "iowa-%40-tennessee",
      "away": "IOWA",
      "home": "TENN",
      "dk_away_anchor": "Iowa",
      "dk_home_anchor": "Tennessee",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-19",
      "kalshi_event": "KXNCAAFGAME-26DEC19BSUTEX",
      "dk_event_id": "35153351",
      "dk_slug": "boise-state-%40-texas",
      "away": "BSU",
      "home": "TEX",
      "dk_away_anchor": "Boise State",
      "dk_home_anchor": "Texas",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-19",
      "kalshi_event": "KXNCAAFGAME-26DEC19TTUMIA",
      "dk_event_id": "35153369",
      "dk_slug": "texas-tech-%40-miami-fl",
      "away": "TTU",
      "home": "MIA",
      "dk_away_anchor": "Texas Tech",
      "dk_home_anchor": "Miami FL",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-19",
      "kalshi_event": "KXNCAAFGAME-26DEC19SDAKSDST",
      "dk_event_id": "35204548",
      "dk_slug": "south-dakota-%40-south-dakota-state",
      "away": "SDAK",
      "home": "SDST",
      "dk_away_anchor": "South Dakota",
      "dk_home_anchor": "South Dakota State",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf?nav_1=fcs"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-19",
      "kalshi_event": "KXNCAAFGAME-26DEC19SFAMTST",
      "dk_event_id": "35204551",
      "dk_slug": "stephen-f.-austin-%40-montana-state",
      "away": "SFA",
      "home": "MTST",
      "dk_away_anchor": "Stephen F. Austin",
      "dk_home_anchor": "Montana State",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf?nav_1=fcs"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-21",
      "kalshi_event": "KXNCAAFGAME-26DEC21APPMTU",
      "dk_event_id": "35157459",
      "dk_slug": "appalachian-state-%40-middle-tennessee",
      "away": "APP",
      "home": "MTU",
      "dk_away_anchor": "Appalachian State",
      "dk_home_anchor": "Middle Tennessee",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-21",
      "kalshi_event": "KXNCAAFGAME-26DEC21WMUTXST",
      "dk_event_id": "35157458",
      "dk_slug": "western-michigan-%40-texas-state",
      "away": "WMU",
      "home": "TXST",
      "dk_away_anchor": "Western Michigan",
      "dk_home_anchor": "Texas State",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-22",
      "kalshi_event": "KXNCAAFGAME-26DEC22DELMOH",
      "dk_event_id": "35159058",
      "dk_slug": "delaware-%40-miami-oh",
      "away": "DEL",
      "home": "MOH",
      "dk_away_anchor": "Delaware",
      "dk_home_anchor": "Miami OH",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-22",
      "kalshi_event": "KXNCAAFGAME-26DEC22TOLGASO",
      "dk_event_id": "35157457",
      "dk_slug": "toledo-%40-georgia-southern",
      "away": "TOL",
      "home": "GASO",
      "dk_away_anchor": "Toledo",
      "dk_home_anchor": "Georgia Southern",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-22",
      "kalshi_event": "KXNCAAFGAME-26DEC22ASUWASH",
      "dk_event_id": "35157456",
      "dk_slug": "arizona-state-%40-washington",
      "away": "ASU",
      "home": "WASH",
      "dk_away_anchor": "Arizona State",
      "dk_home_anchor": "Washington",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-23",
      "kalshi_event": "KXNCAAFGAME-26DEC23ULLJVST",
      "dk_event_id": "35159064",
      "dk_slug": "louisiana-%40-jacksonville-state",
      "away": "ULL",
      "home": "JVST",
      "dk_away_anchor": "Louisiana",
      "dk_home_anchor": "Jacksonville State",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-23",
      "kalshi_event": "KXNCAAFGAME-26DEC23UTSAAFA",
      "dk_event_id": "35157455",
      "dk_slug": "utsa-%40-air-force",
      "away": "UTSA",
      "home": "AFA",
      "dk_away_anchor": "UTSA",
      "dk_home_anchor": "Air Force",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-23",
      "kalshi_event": "KXNCAAFGAME-26DEC23STANORST",
      "dk_event_id": "35157454",
      "dk_slug": "stanford-%40-oregon-state",
      "away": "STAN",
      "home": "ORST",
      "dk_away_anchor": "Stanford",
      "dk_home_anchor": "Oregon State",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-23",
      "kalshi_event": "KXNCAAFGAME-26DEC23LIBUNM",
      "dk_event_id": "35157452",
      "dk_slug": "liberty-%40-new-mexico",
      "away": "LIB",
      "home": "UNM",
      "dk_away_anchor": "Liberty",
      "dk_home_anchor": "New Mexico",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-24",
      "kalshi_event": "KXNCAAFGAME-26DEC24WYOTULN",
      "dk_event_id": "35159065",
      "dk_slug": "wyoming-%40-tulane",
      "away": "WYO",
      "home": "TULN",
      "dk_away_anchor": "Wyoming",
      "dk_home_anchor": "Tulane",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-24",
      "kalshi_event": "KXNCAAFGAME-26DEC24SDSUUNLV",
      "dk_event_id": "35159066",
      "dk_slug": "san-diego-state-%40-unlv",
      "away": "SDSU",
      "home": "UNLV",
      "dk_away_anchor": "San Diego State",
      "dk_home_anchor": "UNLV",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-26",
      "kalshi_event": "KXNCAAFGAME-26DEC26UVANW",
      "dk_event_id": "35159069",
      "dk_slug": "virginia-%40-northwestern",
      "away": "UVA",
      "home": "NW",
      "dk_away_anchor": "Virginia",
      "dk_home_anchor": "Northwestern",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-26",
      "kalshi_event": "KXNCAAFGAME-26DEC26JMUPITT",
      "dk_event_id": "35159067",
      "dk_slug": "james-madison-%40-pittsburgh",
      "away": "JMU",
      "home": "PITT",
      "dk_away_anchor": "James Madison",
      "dk_home_anchor": "Pittsburgh",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-26",
      "kalshi_event": "KXNCAAFGAME-26DEC26ILLUNC",
      "dk_event_id": "35159068",
      "dk_slug": "illinois-%40-north-carolina",
      "away": "ILL",
      "home": "UNC",
      "dk_away_anchor": "Illinois",
      "dk_home_anchor": "North Carolina",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-26",
      "kalshi_event": "KXNCAAFGAME-26DEC26MRSHCMU",
      "dk_event_id": "35159070",
      "dk_slug": "marshall-%40-central-michigan",
      "away": "MRSH",
      "home": "CMU",
      "dk_away_anchor": "Marshall",
      "dk_home_anchor": "Central Michigan",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-26",
      "kalshi_event": "KXNCAAFGAME-26DEC26MINNUCF",
      "dk_event_id": "35159071",
      "dk_slug": "minnesota-%40-ucf",
      "away": "MINN",
      "home": "UCF",
      "dk_away_anchor": "Minnesota",
      "dk_home_anchor": "UCF",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-28",
      "kalshi_event": "KXNCAAFGAME-26DEC28ARMYVT",
      "dk_event_id": "35159072",
      "dk_slug": "army-%40-virginia-tech",
      "away": "ARMY",
      "home": "VT",
      "dk_away_anchor": "Army",
      "dk_home_anchor": "Virginia Tech",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-28",
      "kalshi_event": "KXNCAAFGAME-26DEC28DUKEARIZ",
      "dk_event_id": "35159073",
      "dk_slug": "duke-%40-arizona",
      "away": "DUKE",
      "home": "ARIZ",
      "dk_away_anchor": "Duke",
      "dk_home_anchor": "Arizona",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-29",
      "kalshi_event": "KXNCAAFGAME-26DEC29ECUSCAR",
      "dk_event_id": "35159074",
      "dk_slug": "east-carolina-%40-south-carolina",
      "away": "ECU",
      "home": "SCAR",
      "dk_away_anchor": "East Carolina",
      "dk_home_anchor": "South Carolina",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-29",
      "kalshi_event": "KXNCAAFGAME-26DEC29OKSTCLEM",
      "dk_event_id": "35159081",
      "dk_slug": "oklahoma-state-%40-clemson",
      "away": "OKST",
      "home": "CLEM",
      "dk_away_anchor": "Oklahoma State",
      "dk_home_anchor": "Clemson",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-29",
      "kalshi_event": "KXNCAAFGAME-26DEC29HOUORE",
      "dk_event_id": "35159075",
      "dk_slug": "houston-%40-oregon",
      "away": "HOU",
      "home": "ORE",
      "dk_away_anchor": "Houston",
      "dk_home_anchor": "Oregon",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-30",
      "kalshi_event": "KXNCAAFGAME-26DEC30LOUAUB",
      "dk_event_id": "35159077",
      "dk_slug": "louisville-%40-auburn",
      "away": "LOU",
      "home": "AUB",
      "dk_away_anchor": "Louisville",
      "dk_home_anchor": "Auburn",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2026-12-30",
      "kalshi_event": "KXNCAAFGAME-26DEC30PSUUK",
      "dk_event_id": "35159076",
      "dk_slug": "penn-state-%40-kentucky",
      "away": "PSU",
      "home": "UK",
      "dk_away_anchor": "Penn State",
      "dk_home_anchor": "Kentucky",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2027-01-02",
      "kalshi_event": "KXNCAAFGAME-27JAN02OKLAWIS",
      "dk_event_id": "35159078",
      "dk_slug": "oklahoma-%40-wisconsin",
      "away": "OKLA",
      "home": "WIS",
      "dk_away_anchor": "Oklahoma",
      "dk_home_anchor": "Wisconsin",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2027-01-02",
      "kalshi_event": "KXNCAAFGAME-27JAN02MEMLT",
      "dk_event_id": "35159082",
      "dk_slug": "memphis-%40-louisiana-tech",
      "away": "MEM",
      "home": "LT",
      "dk_away_anchor": "Memphis",
      "dk_home_anchor": "Louisiana Tech",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2027-01-02",
      "kalshi_event": "KXNCAAFGAME-27JAN02OHIONDSU",
      "dk_event_id": "35159079",
      "dk_slug": "ohio-%40-north-dakota-state",
      "away": "OHIO",
      "home": "NDSU",
      "dk_away_anchor": "Ohio",
      "dk_home_anchor": "North Dakota State",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    },
    {
      "league": "NCAAF",
      "date": "2027-01-02",
      "kalshi_event": "KXNCAAFGAME-27JAN02ISULSU",
      "dk_event_id": "35159080",
      "dk_slug": "iowa-state-%40-lsu",
      "away": "ISU",
      "home": "LSU",
      "dk_away_anchor": "Iowa State",
      "dk_home_anchor": "LSU",
      "kalshi_source": "events?series_ticker=KXNCAAFGAME",
      "dk_source": "leagues/football/ncaaf"
    }
  ],
  "gaps_logged": [
    "Kalshi has Dec 16 games (DAL-BKN, SAS-TOR, MIA-MEM, SAC-OKC, UTA-CHI) whose DK event ids were not observed this session; omitted.",
    "DK lists Dec 17 games (DAL-PHI 35200572, ATL-DEN 35200573) but Kalshi had no Dec 17 KXNBAGAME events observed; omitted.",
    "Kalshi IND-TEN (Dec 20) was observed but its DK event id was not in the captured league page chunk; omitted.",
    "Kalshi NE-KC (Dec 21) DK page 34118257 was observed but the Kalshi event ticker was not observed; omitted.",
    "NBA Dec 18+ games exist on Kalshi but DK had not listed them at capture time.",
    "NBA Dec 18+ still unlisted by DraftKings as of 2026-12-17T16:30Z (league page shows only Dec 17 games); Kalshi Dec 18+ KXNBAGAME events remain unpaired (arena-bd3765a1).",
    "Kalshi KXNCAAFGAME events KXNCAAFGAME-26DEC31FLANEB, -26DEC31SMUUCLA, -26DEC31USCMISS, -26DEC31BAYMIZZ: DK event URLs not observed within the fetched league-page chunks; omitted rather than inferred (arena-bd3765a1).",
    "NFL event-page moneyline renders through the reader remained empty or HTTP 429 on 2026-12-17T16:0xZ; fail-closed no_signal (arena-bd3765a1)."
  ]
};
// Supabase Edge Runtime's WebCrypto does not support Ed25519 ("unsupported
// algorithm"), so the Ed25519 path uses vendored @noble/ed25519 v1.7.3 (MIT).
// RSA-PSS keys continue through crypto.subtle.
/* Vendored from @noble/ed25519 v1.7.3 (MIT License, (c) Paul Miller).
 * Source: npm @noble/ed25519@1.7.3 lib/esm/index.js
 * Transforms for Supabase Edge Runtime:
 *   - removed 'import * as nodeCrypto from crypto' (node fallbacks unused;
 *     runtime uses WebCrypto subtle.digest('SHA-512') via self.crypto)
 *   - 'node: nodeCrypto' -> 'node: undefined'
 * No other changes to signing logic. */
/*! noble-ed25519 - MIT License (c) 2019 Paul Miller (paulmillr.com) */
const _0n = BigInt(0);
const _1n = BigInt(1);
const _2n = BigInt(2);
const _8n = BigInt(8);
const CU_O = BigInt('7237005577332262213973186563042994240857116359379907606001950938285454250989');
const CURVE = Object.freeze({
    a: BigInt(-1),
    d: BigInt('37095705934669439343138083508754565189542113879843219016388785533085940283555'),
    P: BigInt('57896044618658097711785492504343953926634992332820282019728792003956564819949'),
    l: CU_O,
    n: CU_O,
    h: BigInt(8),
    Gx: BigInt('15112221349535400772501151409588531511454012693041857206046113283949847762202'),
    Gy: BigInt('46316835694926478169428394003475163141307993866256225615783033603165251855960'),
});
{ CURVE };
const POW_2_256 = BigInt('0x10000000000000000000000000000000000000000000000000000000000000000');
const SQRT_M1 = BigInt('19681161376707505956807079304988542015446066515923890162744021073123829784752');
const SQRT_D = BigInt('6853475219497561581579357271197624642482790079785650197046958215289687604742');
const SQRT_AD_MINUS_ONE = BigInt('25063068953384623474111414158702152701244531502492656460079210482610430750235');
const INVSQRT_A_MINUS_D = BigInt('54469307008909316920995813868745141605393597292927456921205312896311721017578');
const ONE_MINUS_D_SQ = BigInt('1159843021668779879193775521855586647937357759715417654439879720876111806838');
const D_MINUS_ONE_SQ = BigInt('40440834346308536858101042469323190826248399146238708352240133220865137265952');
class ExtendedPoint {
    constructor(x, y, z, t) {
        this.x = x;
        this.y = y;
        this.z = z;
        this.t = t;
    }
    static fromAffine(p) {
        if (!(p instanceof Point)) {
            throw new TypeError('ExtendedPoint#fromAffine: expected Point');
        }
        if (p.equals(Point.ZERO))
            return ExtendedPoint.ZERO;
        return new ExtendedPoint(p.x, p.y, _1n, mod(p.x * p.y));
    }
    static toAffineBatch(points) {
        const toInv = invertBatch(points.map((p) => p.z));
        return points.map((p, i) => p.toAffine(toInv[i]));
    }
    static normalizeZ(points) {
        return this.toAffineBatch(points).map(this.fromAffine);
    }
    equals(other) {
        assertExtPoint(other);
        const { x: X1, y: Y1, z: Z1 } = this;
        const { x: X2, y: Y2, z: Z2 } = other;
        const X1Z2 = mod(X1 * Z2);
        const X2Z1 = mod(X2 * Z1);
        const Y1Z2 = mod(Y1 * Z2);
        const Y2Z1 = mod(Y2 * Z1);
        return X1Z2 === X2Z1 && Y1Z2 === Y2Z1;
    }
    negate() {
        return new ExtendedPoint(mod(-this.x), this.y, this.z, mod(-this.t));
    }
    double() {
        const { x: X1, y: Y1, z: Z1 } = this;
        const { a } = CURVE;
        const A = mod(X1 * X1);
        const B = mod(Y1 * Y1);
        const C = mod(_2n * mod(Z1 * Z1));
        const D = mod(a * A);
        const x1y1 = X1 + Y1;
        const E = mod(mod(x1y1 * x1y1) - A - B);
        const G = D + B;
        const F = G - C;
        const H = D - B;
        const X3 = mod(E * F);
        const Y3 = mod(G * H);
        const T3 = mod(E * H);
        const Z3 = mod(F * G);
        return new ExtendedPoint(X3, Y3, Z3, T3);
    }
    add(other) {
        assertExtPoint(other);
        const { x: X1, y: Y1, z: Z1, t: T1 } = this;
        const { x: X2, y: Y2, z: Z2, t: T2 } = other;
        const A = mod((Y1 - X1) * (Y2 + X2));
        const B = mod((Y1 + X1) * (Y2 - X2));
        const F = mod(B - A);
        if (F === _0n)
            return this.double();
        const C = mod(Z1 * _2n * T2);
        const D = mod(T1 * _2n * Z2);
        const E = D + C;
        const G = B + A;
        const H = D - C;
        const X3 = mod(E * F);
        const Y3 = mod(G * H);
        const T3 = mod(E * H);
        const Z3 = mod(F * G);
        return new ExtendedPoint(X3, Y3, Z3, T3);
    }
    subtract(other) {
        return this.add(other.negate());
    }
    precomputeWindow(W) {
        const windows = 1 + 256 / W;
        const points = [];
        let p = this;
        let base = p;
        for (let window = 0; window < windows; window++) {
            base = p;
            points.push(base);
            for (let i = 1; i < 2 ** (W - 1); i++) {
                base = base.add(p);
                points.push(base);
            }
            p = base.double();
        }
        return points;
    }
    wNAF(n, affinePoint) {
        if (!affinePoint && this.equals(ExtendedPoint.BASE))
            affinePoint = Point.BASE;
        const W = (affinePoint && affinePoint._WINDOW_SIZE) || 1;
        if (256 % W) {
            throw new Error('Point#wNAF: Invalid precomputation window, must be power of 2');
        }
        let precomputes = affinePoint && pointPrecomputes.get(affinePoint);
        if (!precomputes) {
            precomputes = this.precomputeWindow(W);
            if (affinePoint && W !== 1) {
                precomputes = ExtendedPoint.normalizeZ(precomputes);
                pointPrecomputes.set(affinePoint, precomputes);
            }
        }
        let p = ExtendedPoint.ZERO;
        let f = ExtendedPoint.BASE;
        const windows = 1 + 256 / W;
        const windowSize = 2 ** (W - 1);
        const mask = BigInt(2 ** W - 1);
        const maxNumber = 2 ** W;
        const shiftBy = BigInt(W);
        for (let window = 0; window < windows; window++) {
            const offset = window * windowSize;
            let wbits = Number(n & mask);
            n >>= shiftBy;
            if (wbits > windowSize) {
                wbits -= maxNumber;
                n += _1n;
            }
            const offset1 = offset;
            const offset2 = offset + Math.abs(wbits) - 1;
            const cond1 = window % 2 !== 0;
            const cond2 = wbits < 0;
            if (wbits === 0) {
                f = f.add(constTimeNegate(cond1, precomputes[offset1]));
            }
            else {
                p = p.add(constTimeNegate(cond2, precomputes[offset2]));
            }
        }
        return ExtendedPoint.normalizeZ([p, f])[0];
    }
    multiply(scalar, affinePoint) {
        return this.wNAF(normalizeScalar(scalar, CURVE.l), affinePoint);
    }
    multiplyUnsafe(scalar) {
        let n = normalizeScalar(scalar, CURVE.l, false);
        const G = ExtendedPoint.BASE;
        const P0 = ExtendedPoint.ZERO;
        if (n === _0n)
            return P0;
        if (this.equals(P0) || n === _1n)
            return this;
        if (this.equals(G))
            return this.wNAF(n);
        let p = P0;
        let d = this;
        while (n > _0n) {
            if (n & _1n)
                p = p.add(d);
            d = d.double();
            n >>= _1n;
        }
        return p;
    }
    isSmallOrder() {
        return this.multiplyUnsafe(CURVE.h).equals(ExtendedPoint.ZERO);
    }
    isTorsionFree() {
        let p = this.multiplyUnsafe(CURVE.l / _2n).double();
        if (CURVE.l % _2n)
            p = p.add(this);
        return p.equals(ExtendedPoint.ZERO);
    }
    toAffine(invZ) {
        const { x, y, z } = this;
        const is0 = this.equals(ExtendedPoint.ZERO);
        if (invZ == null)
            invZ = is0 ? _8n : invert(z);
        const ax = mod(x * invZ);
        const ay = mod(y * invZ);
        const zz = mod(z * invZ);
        if (is0)
            return Point.ZERO;
        if (zz !== _1n)
            throw new Error('invZ was invalid');
        return new Point(ax, ay);
    }
    fromRistrettoBytes() {
        legacyRist();
    }
    toRistrettoBytes() {
        legacyRist();
    }
    fromRistrettoHash() {
        legacyRist();
    }
}
ExtendedPoint.BASE = new ExtendedPoint(CURVE.Gx, CURVE.Gy, _1n, mod(CURVE.Gx * CURVE.Gy));
ExtendedPoint.ZERO = new ExtendedPoint(_0n, _1n, _1n, _0n);
function constTimeNegate(condition, item) {
    const neg = item.negate();
    return condition ? neg : item;
}
function assertExtPoint(other) {
    if (!(other instanceof ExtendedPoint))
        throw new TypeError('ExtendedPoint expected');
}
function assertRstPoint(other) {
    if (!(other instanceof RistrettoPoint))
        throw new TypeError('RistrettoPoint expected');
}
function legacyRist() {
    throw new Error('Legacy method: switch to RistrettoPoint');
}
class RistrettoPoint {
    constructor(ep) {
        this.ep = ep;
    }
    static calcElligatorRistrettoMap(r0) {
        const { d } = CURVE;
        const r = mod(SQRT_M1 * r0 * r0);
        const Ns = mod((r + _1n) * ONE_MINUS_D_SQ);
        let c = BigInt(-1);
        const D = mod((c - d * r) * mod(r + d));
        let { isValid: Ns_D_is_sq, value: s } = uvRatio(Ns, D);
        let s_ = mod(s * r0);
        if (!edIsNegative(s_))
            s_ = mod(-s_);
        if (!Ns_D_is_sq)
            s = s_;
        if (!Ns_D_is_sq)
            c = r;
        const Nt = mod(c * (r - _1n) * D_MINUS_ONE_SQ - D);
        const s2 = s * s;
        const W0 = mod((s + s) * D);
        const W1 = mod(Nt * SQRT_AD_MINUS_ONE);
        const W2 = mod(_1n - s2);
        const W3 = mod(_1n + s2);
        return new ExtendedPoint(mod(W0 * W3), mod(W2 * W1), mod(W1 * W3), mod(W0 * W2));
    }
    static hashToCurve(hex) {
        hex = ensureBytes(hex, 64);
        const r1 = bytes255ToNumberLE(hex.slice(0, 32));
        const R1 = this.calcElligatorRistrettoMap(r1);
        const r2 = bytes255ToNumberLE(hex.slice(32, 64));
        const R2 = this.calcElligatorRistrettoMap(r2);
        return new RistrettoPoint(R1.add(R2));
    }
    static fromHex(hex) {
        hex = ensureBytes(hex, 32);
        const { a, d } = CURVE;
        const emsg = 'RistrettoPoint.fromHex: the hex is not valid encoding of RistrettoPoint';
        const s = bytes255ToNumberLE(hex);
        if (!equalBytes(numberTo32BytesLE(s), hex) || edIsNegative(s))
            throw new Error(emsg);
        const s2 = mod(s * s);
        const u1 = mod(_1n + a * s2);
        const u2 = mod(_1n - a * s2);
        const u1_2 = mod(u1 * u1);
        const u2_2 = mod(u2 * u2);
        const v = mod(a * d * u1_2 - u2_2);
        const { isValid, value: I } = invertSqrt(mod(v * u2_2));
        const Dx = mod(I * u2);
        const Dy = mod(I * Dx * v);
        let x = mod((s + s) * Dx);
        if (edIsNegative(x))
            x = mod(-x);
        const y = mod(u1 * Dy);
        const t = mod(x * y);
        if (!isValid || edIsNegative(t) || y === _0n)
            throw new Error(emsg);
        return new RistrettoPoint(new ExtendedPoint(x, y, _1n, t));
    }
    toRawBytes() {
        let { x, y, z, t } = this.ep;
        const u1 = mod(mod(z + y) * mod(z - y));
        const u2 = mod(x * y);
        const u2sq = mod(u2 * u2);
        const { value: invsqrt } = invertSqrt(mod(u1 * u2sq));
        const D1 = mod(invsqrt * u1);
        const D2 = mod(invsqrt * u2);
        const zInv = mod(D1 * D2 * t);
        let D;
        if (edIsNegative(t * zInv)) {
            let _x = mod(y * SQRT_M1);
            let _y = mod(x * SQRT_M1);
            x = _x;
            y = _y;
            D = mod(D1 * INVSQRT_A_MINUS_D);
        }
        else {
            D = D2;
        }
        if (edIsNegative(x * zInv))
            y = mod(-y);
        let s = mod((z - y) * D);
        if (edIsNegative(s))
            s = mod(-s);
        return numberTo32BytesLE(s);
    }
    toHex() {
        return bytesToHex(this.toRawBytes());
    }
    toString() {
        return this.toHex();
    }
    equals(other) {
        assertRstPoint(other);
        const a = this.ep;
        const b = other.ep;
        const one = mod(a.x * b.y) === mod(a.y * b.x);
        const two = mod(a.y * b.y) === mod(a.x * b.x);
        return one || two;
    }
    add(other) {
        assertRstPoint(other);
        return new RistrettoPoint(this.ep.add(other.ep));
    }
    subtract(other) {
        assertRstPoint(other);
        return new RistrettoPoint(this.ep.subtract(other.ep));
    }
    multiply(scalar) {
        return new RistrettoPoint(this.ep.multiply(scalar));
    }
    multiplyUnsafe(scalar) {
        return new RistrettoPoint(this.ep.multiplyUnsafe(scalar));
    }
}
RistrettoPoint.BASE = new RistrettoPoint(ExtendedPoint.BASE);
RistrettoPoint.ZERO = new RistrettoPoint(ExtendedPoint.ZERO);
const pointPrecomputes = new WeakMap();
class Point {
    constructor(x, y) {
        this.x = x;
        this.y = y;
    }
    _setWindowSize(windowSize) {
        this._WINDOW_SIZE = windowSize;
        pointPrecomputes.delete(this);
    }
    static fromHex(hex, strict = true) {
        const { d, P } = CURVE;
        hex = ensureBytes(hex, 32);
        const normed = hex.slice();
        normed[31] = hex[31] & ~0x80;
        const y = bytesToNumberLE(normed);
        if (strict && y >= P)
            throw new Error('Expected 0 < hex < P');
        if (!strict && y >= POW_2_256)
            throw new Error('Expected 0 < hex < 2**256');
        const y2 = mod(y * y);
        const u = mod(y2 - _1n);
        const v = mod(d * y2 + _1n);
        let { isValid, value: x } = uvRatio(u, v);
        if (!isValid)
            throw new Error('Point.fromHex: invalid y coordinate');
        const isXOdd = (x & _1n) === _1n;
        const isLastByteOdd = (hex[31] & 0x80) !== 0;
        if (isLastByteOdd !== isXOdd) {
            x = mod(-x);
        }
        return new Point(x, y);
    }
    static async fromPrivateKey(privateKey) {
        return (await getExtendedPublicKey(privateKey)).point;
    }
    toRawBytes() {
        const bytes = numberTo32BytesLE(this.y);
        bytes[31] |= this.x & _1n ? 0x80 : 0;
        return bytes;
    }
    toHex() {
        return bytesToHex(this.toRawBytes());
    }
    toX25519() {
        const { y } = this;
        const u = mod((_1n + y) * invert(_1n - y));
        return numberTo32BytesLE(u);
    }
    isTorsionFree() {
        return ExtendedPoint.fromAffine(this).isTorsionFree();
    }
    equals(other) {
        return this.x === other.x && this.y === other.y;
    }
    negate() {
        return new Point(mod(-this.x), this.y);
    }
    add(other) {
        return ExtendedPoint.fromAffine(this).add(ExtendedPoint.fromAffine(other)).toAffine();
    }
    subtract(other) {
        return this.add(other.negate());
    }
    multiply(scalar) {
        return ExtendedPoint.fromAffine(this).multiply(scalar, this).toAffine();
    }
}
Point.BASE = new Point(CURVE.Gx, CURVE.Gy);
Point.ZERO = new Point(_0n, _1n);
class Signature {
    constructor(r, s) {
        this.r = r;
        this.s = s;
        this.assertValidity();
    }
    static fromHex(hex) {
        const bytes = ensureBytes(hex, 64);
        const r = Point.fromHex(bytes.slice(0, 32), false);
        const s = bytesToNumberLE(bytes.slice(32, 64));
        return new Signature(r, s);
    }
    assertValidity() {
        const { r, s } = this;
        if (!(r instanceof Point))
            throw new Error('Expected Point instance');
        normalizeScalar(s, CURVE.l, false);
        return this;
    }
    toRawBytes() {
        const u8 = new Uint8Array(64);
        u8.set(this.r.toRawBytes());
        u8.set(numberTo32BytesLE(this.s), 32);
        return u8;
    }
    toHex() {
        return bytesToHex(this.toRawBytes());
    }
}
{ ExtendedPoint, RistrettoPoint, Point, Signature };
function concatBytes(...arrays) {
    if (!arrays.every((a) => a instanceof Uint8Array))
        throw new Error('Expected Uint8Array list');
    if (arrays.length === 1)
        return arrays[0];
    const length = arrays.reduce((a, arr) => a + arr.length, 0);
    const result = new Uint8Array(length);
    for (let i = 0, pad = 0; i < arrays.length; i++) {
        const arr = arrays[i];
        result.set(arr, pad);
        pad += arr.length;
    }
    return result;
}
const hexes = Array.from({ length: 256 }, (v, i) => i.toString(16).padStart(2, '0'));
function bytesToHex(uint8a) {
    if (!(uint8a instanceof Uint8Array))
        throw new Error('Uint8Array expected');
    let hex = '';
    for (let i = 0; i < uint8a.length; i++) {
        hex += hexes[uint8a[i]];
    }
    return hex;
}
function hexToBytes(hex) {
    if (typeof hex !== 'string') {
        throw new TypeError('hexToBytes: expected string, got ' + typeof hex);
    }
    if (hex.length % 2)
        throw new Error('hexToBytes: received invalid unpadded hex');
    const array = new Uint8Array(hex.length / 2);
    for (let i = 0; i < array.length; i++) {
        const j = i * 2;
        const hexByte = hex.slice(j, j + 2);
        const byte = Number.parseInt(hexByte, 16);
        if (Number.isNaN(byte) || byte < 0)
            throw new Error('Invalid byte sequence');
        array[i] = byte;
    }
    return array;
}
function numberTo32BytesBE(num) {
    const length = 32;
    const hex = num.toString(16).padStart(length * 2, '0');
    return hexToBytes(hex);
}
function numberTo32BytesLE(num) {
    return numberTo32BytesBE(num).reverse();
}
function edIsNegative(num) {
    return (mod(num) & _1n) === _1n;
}
function bytesToNumberLE(uint8a) {
    if (!(uint8a instanceof Uint8Array))
        throw new Error('Expected Uint8Array');
    return BigInt('0x' + bytesToHex(Uint8Array.from(uint8a).reverse()));
}
const MAX_255B = BigInt('0x7fffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff');
function bytes255ToNumberLE(bytes) {
    return mod(bytesToNumberLE(bytes) & MAX_255B);
}
function mod(a, b = CURVE.P) {
    const res = a % b;
    return res >= _0n ? res : b + res;
}
function invert(number, modulo = CURVE.P) {
    if (number === _0n || modulo <= _0n) {
        throw new Error(`invert: expected positive integers, got n=${number} mod=${modulo}`);
    }
    let a = mod(number, modulo);
    let b = modulo;
    let x = _0n, y = _1n, u = _1n, v = _0n;
    while (a !== _0n) {
        const q = b / a;
        const r = b % a;
        const m = x - u * q;
        const n = y - v * q;
        b = a, a = r, x = u, y = v, u = m, v = n;
    }
    const gcd = b;
    if (gcd !== _1n)
        throw new Error('invert: does not exist');
    return mod(x, modulo);
}
function invertBatch(nums, p = CURVE.P) {
    const tmp = new Array(nums.length);
    const lastMultiplied = nums.reduce((acc, num, i) => {
        if (num === _0n)
            return acc;
        tmp[i] = acc;
        return mod(acc * num, p);
    }, _1n);
    const inverted = invert(lastMultiplied, p);
    nums.reduceRight((acc, num, i) => {
        if (num === _0n)
            return acc;
        tmp[i] = mod(acc * tmp[i], p);
        return mod(acc * num, p);
    }, inverted);
    return tmp;
}
function pow2(x, power) {
    const { P } = CURVE;
    let res = x;
    while (power-- > _0n) {
        res *= res;
        res %= P;
    }
    return res;
}
function pow_2_252_3(x) {
    const { P } = CURVE;
    const _5n = BigInt(5);
    const _10n = BigInt(10);
    const _20n = BigInt(20);
    const _40n = BigInt(40);
    const _80n = BigInt(80);
    const x2 = (x * x) % P;
    const b2 = (x2 * x) % P;
    const b4 = (pow2(b2, _2n) * b2) % P;
    const b5 = (pow2(b4, _1n) * x) % P;
    const b10 = (pow2(b5, _5n) * b5) % P;
    const b20 = (pow2(b10, _10n) * b10) % P;
    const b40 = (pow2(b20, _20n) * b20) % P;
    const b80 = (pow2(b40, _40n) * b40) % P;
    const b160 = (pow2(b80, _80n) * b80) % P;
    const b240 = (pow2(b160, _80n) * b80) % P;
    const b250 = (pow2(b240, _10n) * b10) % P;
    const pow_p_5_8 = (pow2(b250, _2n) * x) % P;
    return { pow_p_5_8, b2 };
}
function uvRatio(u, v) {
    const v3 = mod(v * v * v);
    const v7 = mod(v3 * v3 * v);
    const pow = pow_2_252_3(u * v7).pow_p_5_8;
    let x = mod(u * v3 * pow);
    const vx2 = mod(v * x * x);
    const root1 = x;
    const root2 = mod(x * SQRT_M1);
    const useRoot1 = vx2 === u;
    const useRoot2 = vx2 === mod(-u);
    const noRoot = vx2 === mod(-u * SQRT_M1);
    if (useRoot1)
        x = root1;
    if (useRoot2 || noRoot)
        x = root2;
    if (edIsNegative(x))
        x = mod(-x);
    return { isValid: useRoot1 || useRoot2, value: x };
}
function invertSqrt(number) {
    return uvRatio(_1n, number);
}
function modlLE(hash) {
    return mod(bytesToNumberLE(hash), CURVE.l);
}
function equalBytes(b1, b2) {
    if (b1.length !== b2.length) {
        return false;
    }
    for (let i = 0; i < b1.length; i++) {
        if (b1[i] !== b2[i]) {
            return false;
        }
    }
    return true;
}
function ensureBytes(hex, expectedLength) {
    const bytes = hex instanceof Uint8Array ? Uint8Array.from(hex) : hexToBytes(hex);
    if (typeof expectedLength === 'number' && bytes.length !== expectedLength)
        throw new Error(`Expected ${expectedLength} bytes`);
    return bytes;
}
function normalizeScalar(num, max, strict = true) {
    if (!max)
        throw new TypeError('Specify max value');
    if (typeof num === 'number' && Number.isSafeInteger(num))
        num = BigInt(num);
    if (typeof num === 'bigint' && num < max) {
        if (strict) {
            if (_0n < num)
                return num;
        }
        else {
            if (_0n <= num)
                return num;
        }
    }
    throw new TypeError('Expected valid scalar: 0 < scalar < max');
}
function adjustBytes25519(bytes) {
    bytes[0] &= 248;
    bytes[31] &= 127;
    bytes[31] |= 64;
    return bytes;
}
function decodeScalar25519(n) {
    return bytesToNumberLE(adjustBytes25519(ensureBytes(n, 32)));
}
function checkPrivateKey(key) {
    key =
        typeof key === 'bigint' || typeof key === 'number'
            ? numberTo32BytesBE(normalizeScalar(key, POW_2_256))
            : ensureBytes(key);
    if (key.length !== 32)
        throw new Error(`Expected 32 bytes`);
    return key;
}
function getKeyFromHash(hashed) {
    const head = adjustBytes25519(hashed.slice(0, 32));
    const prefix = hashed.slice(32, 64);
    const scalar = modlLE(head);
    const point = Point.BASE.multiply(scalar);
    const pointBytes = point.toRawBytes();
    return { head, prefix, scalar, point, pointBytes };
}
let _sha512Sync;
function sha512s(...m) {
    if (typeof _sha512Sync !== 'function')
        throw new Error('utils.sha512Sync must be set to use sync methods');
    return _sha512Sync(...m);
}
async function getExtendedPublicKey(key) {
    return getKeyFromHash(await utils.sha512(checkPrivateKey(key)));
}
function getExtendedPublicKeySync(key) {
    return getKeyFromHash(sha512s(checkPrivateKey(key)));
}
async function getPublicKey(privateKey) {
    return (await getExtendedPublicKey(privateKey)).pointBytes;
}
function getPublicKeySync(privateKey) {
    return getExtendedPublicKeySync(privateKey).pointBytes;
}
async function sign(message, privateKey) {
    message = ensureBytes(message);
    const { prefix, scalar, pointBytes } = await getExtendedPublicKey(privateKey);
    const r = modlLE(await utils.sha512(prefix, message));
    const R = Point.BASE.multiply(r);
    const k = modlLE(await utils.sha512(R.toRawBytes(), pointBytes, message));
    const s = mod(r + k * scalar, CURVE.l);
    return new Signature(R, s).toRawBytes();
}
function signSync(message, privateKey) {
    message = ensureBytes(message);
    const { prefix, scalar, pointBytes } = getExtendedPublicKeySync(privateKey);
    const r = modlLE(sha512s(prefix, message));
    const R = Point.BASE.multiply(r);
    const k = modlLE(sha512s(R.toRawBytes(), pointBytes, message));
    const s = mod(r + k * scalar, CURVE.l);
    return new Signature(R, s).toRawBytes();
}
function prepareVerification(sig, message, publicKey) {
    message = ensureBytes(message);
    if (!(publicKey instanceof Point))
        publicKey = Point.fromHex(publicKey, false);
    const { r, s } = sig instanceof Signature ? sig.assertValidity() : Signature.fromHex(sig);
    const SB = ExtendedPoint.BASE.multiplyUnsafe(s);
    return { r, s, SB, pub: publicKey, msg: message };
}
function finishVerification(publicKey, r, SB, hashed) {
    const k = modlLE(hashed);
    const kA = ExtendedPoint.fromAffine(publicKey).multiplyUnsafe(k);
    const RkA = ExtendedPoint.fromAffine(r).add(kA);
    return RkA.subtract(SB).multiplyUnsafe(CURVE.h).equals(ExtendedPoint.ZERO);
}
async function verify(sig, message, publicKey) {
    const { r, SB, msg, pub } = prepareVerification(sig, message, publicKey);
    const hashed = await utils.sha512(r.toRawBytes(), pub.toRawBytes(), msg);
    return finishVerification(pub, r, SB, hashed);
}
function verifySync(sig, message, publicKey) {
    const { r, SB, msg, pub } = prepareVerification(sig, message, publicKey);
    const hashed = sha512s(r.toRawBytes(), pub.toRawBytes(), msg);
    return finishVerification(pub, r, SB, hashed);
}
const sync = {
    getExtendedPublicKey: getExtendedPublicKeySync,
    getPublicKey: getPublicKeySync,
    sign: signSync,
    verify: verifySync,
};
async function getSharedSecret(privateKey, publicKey) {
    const { head } = await getExtendedPublicKey(privateKey);
    const u = Point.fromHex(publicKey).toX25519();
    return curve25519.scalarMult(head, u);
}
Point.BASE._setWindowSize(8);
function cswap(swap, x_2, x_3) {
    const dummy = mod(swap * (x_2 - x_3));
    x_2 = mod(x_2 - dummy);
    x_3 = mod(x_3 + dummy);
    return [x_2, x_3];
}
function montgomeryLadder(pointU, scalar) {
    const { P } = CURVE;
    const u = normalizeScalar(pointU, P);
    const k = normalizeScalar(scalar, P);
    const a24 = BigInt(121665);
    const x_1 = u;
    let x_2 = _1n;
    let z_2 = _0n;
    let x_3 = u;
    let z_3 = _1n;
    let swap = _0n;
    let sw;
    for (let t = BigInt(255 - 1); t >= _0n; t--) {
        const k_t = (k >> t) & _1n;
        swap ^= k_t;
        sw = cswap(swap, x_2, x_3);
        x_2 = sw[0];
        x_3 = sw[1];
        sw = cswap(swap, z_2, z_3);
        z_2 = sw[0];
        z_3 = sw[1];
        swap = k_t;
        const A = x_2 + z_2;
        const AA = mod(A * A);
        const B = x_2 - z_2;
        const BB = mod(B * B);
        const E = AA - BB;
        const C = x_3 + z_3;
        const D = x_3 - z_3;
        const DA = mod(D * A);
        const CB = mod(C * B);
        const dacb = DA + CB;
        const da_cb = DA - CB;
        x_3 = mod(dacb * dacb);
        z_3 = mod(x_1 * mod(da_cb * da_cb));
        x_2 = mod(AA * BB);
        z_2 = mod(E * (AA + mod(a24 * E)));
    }
    sw = cswap(swap, x_2, x_3);
    x_2 = sw[0];
    x_3 = sw[1];
    sw = cswap(swap, z_2, z_3);
    z_2 = sw[0];
    z_3 = sw[1];
    const { pow_p_5_8, b2 } = pow_2_252_3(z_2);
    const xp2 = mod(pow2(pow_p_5_8, BigInt(3)) * b2);
    return mod(x_2 * xp2);
}
function encodeUCoordinate(u) {
    return numberTo32BytesLE(mod(u, CURVE.P));
}
function decodeUCoordinate(uEnc) {
    const u = ensureBytes(uEnc, 32);
    u[31] &= 127;
    return bytesToNumberLE(u);
}
const curve25519 = {
    BASE_POINT_U: '0900000000000000000000000000000000000000000000000000000000000000',
    scalarMult(privateKey, publicKey) {
        const u = decodeUCoordinate(publicKey);
        const p = decodeScalar25519(privateKey);
        const pu = montgomeryLadder(u, p);
        if (pu === _0n)
            throw new Error('Invalid private or public key received');
        return encodeUCoordinate(pu);
    },
    scalarMultBase(privateKey) {
        return curve25519.scalarMult(privateKey, curve25519.BASE_POINT_U);
    },
};
const crypto = {
    node: undefined,
    web: typeof self === 'object' && 'crypto' in self ? self.crypto : undefined,
};
const utils = {
    bytesToHex,
    hexToBytes,
    concatBytes,
    getExtendedPublicKey,
    mod,
    invert,
    TORSION_SUBGROUP: [
        '0100000000000000000000000000000000000000000000000000000000000000',
        'c7176a703d4dd84fba3c0b760d10670f2a2053fa2c39ccc64ec7fd7792ac037a',
        '0000000000000000000000000000000000000000000000000000000000000080',
        '26e8958fc2b227b045c3f489f2ef98f0d5dfac05d3c63339b13802886d53fc05',
        'ecffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff7f',
        '26e8958fc2b227b045c3f489f2ef98f0d5dfac05d3c63339b13802886d53fc85',
        '0000000000000000000000000000000000000000000000000000000000000000',
        'c7176a703d4dd84fba3c0b760d10670f2a2053fa2c39ccc64ec7fd7792ac03fa',
    ],
    hashToPrivateScalar: (hash) => {
        hash = ensureBytes(hash);
        if (hash.length < 40 || hash.length > 1024)
            throw new Error('Expected 40-1024 bytes of private key as per FIPS 186');
        return mod(bytesToNumberLE(hash), CURVE.l - _1n) + _1n;
    },
    randomBytes: (bytesLength = 32) => {
        if (crypto.web) {
            return crypto.web.getRandomValues(new Uint8Array(bytesLength));
        }
        else if (crypto.node) {
            const { randomBytes } = crypto.node;
            return new Uint8Array(randomBytes(bytesLength).buffer);
        }
        else {
            throw new Error("The environment doesn't have randomBytes function");
        }
    },
    randomPrivateKey: () => {
        return utils.randomBytes(32);
    },
    sha512: async (...messages) => {
        const message = concatBytes(...messages);
        if (crypto.web) {
            const buffer = await crypto.web.subtle.digest('SHA-512', message.buffer);
            return new Uint8Array(buffer);
        }
        else if (crypto.node) {
            return Uint8Array.from(crypto.node.createHash('sha512').update(message).digest());
        }
        else {
            throw new Error("The environment doesn't have sha512 function");
        }
    },
    precompute(windowSize = 8, point = Point.BASE) {
        const cached = point.equals(Point.BASE) ? point : new Point(point.x, point.y);
        cached._setWindowSize(windowSize);
        cached.multiply(_2n);
        return cached;
    },
    sha512Sync: undefined,
};
Object.defineProperties(utils, {
    sha512Sync: {
        configurable: false,
        get() {
            return _sha512Sync;
        },
        set(val) {
            if (!_sha512Sync)
                _sha512Sync = val;
        },
    },
});

const ed25519Sign = sign;

const DEMO_BASE = (Deno.env.get("XV3_KALSHI_BASE_URL") || "https://external-api.demo.kalshi.co").replace(/\/+$/, "");
const ACCESS_KEY_ID = Deno.env.get("XV3_KALSHI_KEY_ID") || "";
const PRIVATE_KEY = Deno.env.get("XV3_KALSHI_PRIVATE_KEY") || "";
const TOKEN = Deno.env.get("XV3_RELAY_TOKEN") || "";
const ALLOWED_ORIGINS = (Deno.env.get("XV3_RELAY_ALLOWED_ORIGINS") || "*").split(",").map((s) => s.trim()).filter(Boolean);

const STRATEGY_ID = "XVENUE_ML_v1";
const PREREG = "strategies/demo_lab/xvenue_ml_v1.json @ sha256:5c65dcd5bd8892eb7b25776188a81bf3bb98308af3e0862aed9a257d6ea345e1";
const NET_THRESHOLD = 0.05;
const MAX_ORDER_USD = 10.0;
const MAX_CONTRACTS = 10;
const MAX_OPEN_CONTRACTS = 30;
const MIN_BOOK = 10;
const PRICE_BAND = [0.05, 0.95];
const PREGAME_BUFFER_S = 120;
const MAX_DK_FETCHES_PER_CYCLE = 3;
const DK_CYCLE_BUDGET_MS = 30_000;

// ---------- helpers ----------
function b64ToBytes(b64: string): Uint8Array {
  const bin = atob(b64.replace(/\s+/g, ""));
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}
function bytesToB64(bytes: Uint8Array): string {
  let bin = "";
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin);
}
function normalizePem(p: string): string {
  const s = (p || "").trim().replace(/\\n/g, "\n");
  if (s.includes("BEGIN")) return s;
  return `-----BEGIN PRIVATE KEY-----\n${s.replace(/\s+/g, "")}\n-----END PRIVATE KEY-----\n`;
}
function pemToDer(p: string): Uint8Array {
  const body = normalizePem(p)
    .replace(/-----[^-]+-----/g, "")
    .replace(/\s+/g, "");
  return b64ToBytes(body);
}

function configured(): boolean {
  return Boolean(ACCESS_KEY_ID && PRIVATE_KEY);
}
function tradesEnabled(): boolean {
  return configured() && ["1", "true", "yes", "on"].includes(
    String(Deno.env.get("XV3_ENABLE_DEMO_TRADES") || "").toLowerCase(),
  );
}

/** Official pre-sign text: timestamp_ms + METHOD + path-without-query. */
async function signHeaders(method: string, signPath: string): Promise<Record<string, string>> {
  if (!configured()) throw new Error("relay_not_configured");
  const ts = Date.now();
  const msg = new TextEncoder().encode(`${ts}${method.toUpperCase()}${signPath}`);
  const der = pemToDer(PRIVATE_KEY);
  let signature: string;
  // Ed25519 PKCS#8 starts 302e020100300506032b657004220420 (48-byte DER).
  const isEd25519 = der.length === 48 && der[0] === 0x30 && der[1] === 0x2e && der[6] === 0x05 &&
    der[9] === 0x2b && der[10] === 0x65 && der[11] === 0x70;
  if (isEd25519) {
    // PKCS#8 Ed25519 = 16-byte prefix (302e020100300506032b657004220420) + 32-byte seed.
    const seed = der.slice(16, 48);
    const sig = await ed25519Sign(msg, seed);
    signature = bytesToB64(sig);
  } else {
    // globalThis.crypto (the vendored noble module shadows the `crypto` identifier).
    const key = await globalThis.crypto.subtle.importKey("pkcs8", der.slice().buffer as ArrayBuffer, { name: "RSA-PSS", hash: "SHA-256" }, false, ["sign"]);
    const sig = await globalThis.crypto.subtle.sign({ name: "RSA-PSS", saltLength: 32 }, key, msg);
    signature = bytesToB64(new Uint8Array(sig));
  }
  return {
    "KALSHI-ACCESS-KEY": ACCESS_KEY_ID,
    "KALSHI-ACCESS-TIMESTAMP": String(ts),
    "KALSHI-ACCESS-SIGNATURE": signature,
  };
}

async function call(
  method: string,
  path: string,
  body?: unknown,
  opts: { auth?: boolean } = {},
): Promise<{ status: number; json: unknown; text: string }> {
  const auth = opts.auth !== false;
  const qIdx = path.indexOf("?");
  const signPath = `/trade-api/v2${qIdx >= 0 ? path.slice(0, qIdx) : path}`;
  const headers: Record<string, string> = { accept: "application/json" };
  if (auth) Object.assign(headers, await signHeaders(method, signPath));
  const init: RequestInit = { method, headers };
  if (body !== undefined) {
    (headers as Record<string, string>)["content-type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  // Kalshi REST paths are rooted at /trade-api/v2 on the demo host.
  const r = await fetch(`${DEMO_BASE}/trade-api/v2${path}`, init);
  const text = await r.text();
  let json: unknown = null;
  try { json = text ? JSON.parse(text) : null; } catch { json = null; }
  return { status: r.status, json, text };
}

/** Fetch every page of a list endpoint; fail closed on any non-200 or truncation.
 *  Cursor contract verified in-repo: responses carry `cursor`, requests take
 *  `cursor=` (tests/test_kalshi_client.py, tests/test_kalshi_live.py). */
async function fetchAllPages(
  basePath: string,
  key: string,
  opts: { maxPages?: number } = {},
): Promise<{ ok: boolean; status: number; items: Array<Record<string, unknown>>; pages: number; truncated?: boolean }> {
  const maxPages = opts.maxPages ?? 5;
  const items: Array<Record<string, unknown>> = [];
  let cursor = "";
  let status = 0;
  for (let page = 0; page < maxPages; page++) {
    const q = `${basePath}${basePath.includes("?") ? "&" : "?"}limit=200` +
      (cursor ? `&cursor=${encodeURIComponent(cursor)}` : "");
    const r = await call("GET", q);
    status = r.status;
    if (r.status !== 200) return { ok: false, status, items, pages: page + 1 };
    const batch = ((r.json as Record<string, unknown>)?.[key] as Array<Record<string, unknown>>) || [];
    items.push(...batch);
    cursor = String((r.json as Record<string, unknown>)?.cursor || "");
    if (!cursor) return { ok: true, status, items, pages: page + 1 };
  }
  return { ok: false, status, items, pages: maxPages, truncated: true };
}

function timingSafeEqualStr(aStr: string, bStr: string): boolean {
  const a = new TextEncoder().encode(aStr);
  const b = new TextEncoder().encode(bStr);
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a[i] ^ b[i];
  return diff === 0;
}
function tokenOk(req: Request): boolean {
  if (!TOKEN) return false;
  const h = req.headers.get("x-relay-token") || "";
  const b = (req.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
  // Header/Bearer only: query-string tokens leak via logs, referrers and run
  // metadata (audit 2026-12-18 arena-416b549b, "do not expose a token in URLs").
  return timingSafeEqualStr(h || b, TOKEN);
}
function tokenConfigured(): boolean {
  return Boolean(TOKEN);
}

// ---------- DraftKings adapter (ported from relay/api/dk.js; fixture-tested) ----------
const AMERICAN = "[+−-]\\d{3,5}(?!\\d)";

function toDecimal(american: string): number | null {
  const n = Number(String(american).replace(/[−]/g, "-"));
  if (!Number.isFinite(n) || n === 0 || Math.abs(n) < 100) return null;
  return n > 0 ? 1 + n / 100 : 1 + 100 / Math.abs(n);
}
function deVig(aA: string, aH: string): { away: number; home: number; vig: number } | null {
  const dA = toDecimal(aA);
  const dH = toDecimal(aH);
  if (!dA || !dH) return null;
  const iA = 1 / dA;
  const iH = 1 / dH;
  const s = iA + iH;
  if (!(s > 0)) return null;
  return { away: iA / s, home: iH / s, vig: s - 1 };
}
function americanFromToken(tok: string): string | null {
  const n = Number(String(tok).replace(/[−]/g, "-"));
  if (!Number.isFinite(n) || Math.abs(n) < 100 || Math.abs(n) > 10000) return null;
  return n > 0 ? `+${n}` : String(n);
}
function splitGlued(line: string): string[] {
  const re = new RegExp(`(\\d)(?=${AMERICAN})`, "g");
  return line.replace(re, "$1\n").split("\n").map((s) => s.trim()).filter(Boolean);
}
function tokenize(text: string): string[] {
  return text.split("\n").map((l) => l.trim()).filter(Boolean).flatMap(splitGlued);
}
interface DkParsed { away_ml: string; home_ml: string; layout: string }

function parseGameLines(rendered: string, awayAnchor: string, homeAnchor: string): DkParsed | null {
  if (typeof rendered !== "string" || !awayAnchor || !homeAnchor) return null;
  const mi = rendered.indexOf("Moneyline");
  if (mi < 0) return null;
  const ai = rendered.indexOf(awayAnchor, mi);
  if (ai < 0) return null;
  const hi = rendered.indexOf(homeAnchor, ai + awayAnchor.length);
  if (hi < 0) return null;
  const slice = rendered.slice(hi + homeAnchor.length, hi + homeAnchor.length + 500);
  const tokens = tokenize(slice);
  if (tokens.length < 10) return null;
  const mlAway = americanFromToken(tokens[4]);
  const mlHome = americanFromToken(tokens[9]);
  if (!mlAway || !mlHome) return null;
  const hasTotals = tokens.some((t) => /^[OoUu]\s*\d/.test(t));
  if (!hasTotals) return null;
  return { away_ml: mlAway, home_ml: mlHome, layout: "full_table_v1" };
}
function parseCompactRow(rendered: string, dkSlug: string, dkEventId: string): DkParsed | null {
  if (typeof rendered !== "string" || !dkSlug || !dkEventId) return null;
  const needle = `/event/${dkSlug}/${dkEventId}`;
  const idx = rendered.indexOf(needle);
  if (idx < 0) return null;
  const start = rendered.lastIndexOf("[", idx);
  if (start < 0) return null;
  const row = rendered.slice(start, idx);
  const m2 = row.match(new RegExp(`[OoUu]\\s*\\d{2,3}(?:\\.\\d)?\\s*(${AMERICAN})\\s+[+-]?\\d{1,2}(?:\\.\\d)?\\s*(${AMERICAN})`));
  const m = row.match(new RegExp(`(${AMERICAN})\\s+(${AMERICAN})`, ""));
  const use = m2 || m;
  if (!use) return null;
  const away_ml = americanFromToken(use[1]);
  const home_ml = americanFromToken(use[2]);
  if (!away_ml || !home_ml) return null;
  return { away_ml, home_ml, layout: "compact_row_v1" };
}

interface DkResult extends Partial<DkParsed> {
  null?: boolean; source_url?: string; reader_url?: string;
  attempts?: Array<Record<string, unknown>>;
}

/**
 * Parse the odds block for one game inside a league/week-page render.
 *
 * Observed layout (data/demo_exec/capture_dk_nfl_2026-12-17T1553Z.md):
 *   [away team link](.../event/<slug>/<id>) at [home team link](.../event/...)
 *   <spread> <juice> "O <line>" <glued: over juice + away ML>
 *   <spread> <juice> "U <line>" <glued: under juice + home ML>
 *   [SGP](.../event/...) ... [More Bets](.../event/...)
 * Anchored between the 2nd and LAST occurrence of the event URL so we never
 * read another game's row. Fails closed on any layout deviation.
 */
function parseWeekPage(rendered: string, slug: string, eventId: string): DkParsed | null {
  if (typeof rendered !== "string" || !slug || !eventId) return null;
  const needle = `/event/${slug}/${eventId}`;
  const idxs: number[] = [];
  let i = rendered.indexOf(needle);
  while (i >= 0) { idxs.push(i); i = rendered.indexOf(needle, i + 1); }
  if (idxs.length < 3) return null; // team links + at least one trailing link
  const from = idxs[1];
  const to = idxs[idxs.length - 1];
  if (to <= from) return null;
  const tokens = tokenize(rendered.slice(from, to));
  let iO = -1;
  let iU = -1;
  tokens.forEach((t, idx) => {
    if (/^[Oo]\s*\d/.test(t)) iO = idx;
    if (/^[Uu]\s*\d/.test(t)) iU = idx;
  });
  if (iO < 0 || iU < 0 || iU < iO) return null;
  if (tokens.length < iU + 3) return null;
  const overJuice = americanFromToken(tokens[iO + 1]);
  const mlAway = americanFromToken(tokens[iO + 2]);
  const underJuice = americanFromToken(tokens[iU + 1]);
  const mlHome = americanFromToken(tokens[iU + 2]);
  if (!overJuice || !mlAway || !underJuice || !mlHome) return null;
  if (mlAway === mlHome) return null;
  return { away_ml: mlAway, home_ml: mlHome, layout: "week_page_v1" };
}

/**
 * Fallback page paths for a map row, observed-only:
 *  - NFL: the week-15 odds page was observed carrying moneylines for every
 *    mapped Dec 19/20 game while EVENT pages rendered empty values (fixture
 *    dk_nfl_render_failure + execute-dry 2026-12-17T1554Z parsed:false x3).
 *    The "page/nfl-odds-week-15" path is date-specific and fails closed
 *    (404 -> parse null) once the season rolls to week 16.
 *  - Otherwise: the row's own dk_source (observed on the map row).
 */
function dkFallbackPaths({ league, source }: { league?: string; source?: string }): string[] {
  const paths: string[] = [];
  if (league === "NFL") paths.push("page/nfl-odds-week-15");
  if (source && /^((page|leagues)\/[A-Za-z0-9._/-]+)$/.test(source)) paths.push(source);
  return [...new Set(paths)];
}

// Per-invocation cache so one rendered page serves every row in a cycle.
const WEEK_CACHE = new Map<string, { text: string; at: number }>();
const WEEK_CACHE_TTL_MS = 120_000;

function weekCacheGet(path: string): string | null {
  const hit = WEEK_CACHE.get(path);
  if (!hit) return null;
  if (Date.now() - hit.at > WEEK_CACHE_TTL_MS) { WEEK_CACHE.delete(path); return null; }
  return hit.text;
}

async function fetchDkMoneyline(
  spec: { slug: string; eventId: string; awayAnchor: string; homeAnchor: string;
    league?: string; source?: string; skipEventPage?: boolean },
  opts: { attempts?: number; timeoutMs?: number; deadline?: number } = {},
): Promise<DkResult> {
  const attempts = opts.attempts ?? 2;
  const timeoutMs = opts.timeoutMs ?? 15_000;
  const deadline = opts.deadline ?? Date.now() + DK_CYCLE_BUDGET_MS;
  const target = `https://sportsbook.draftkings.com/event/${spec.slug}/${spec.eventId}?category=odds&subcategory=game-lines`;
  const attemptsMade: Array<Record<string, unknown>> = [];
  if (!spec.skipEventPage) {
    for (let i = 0; i < attempts; i++) {
      if (Date.now() > deadline && i > 0) break;
      const cb = `${Date.now()}${i}`;
      const readerUrl = `https://r.jina.ai/${target}&cb=${cb}`;
      try {
        const r = await fetch(readerUrl, { signal: AbortSignal.timeout(timeoutMs) });
        const text = await r.text();
        if (!r.ok) { attemptsMade.push({ attempt: i + 1, http: r.status }); continue; }
        const parsed = parseGameLines(text, spec.awayAnchor, spec.homeAnchor) ||
          parseCompactRow(text, spec.slug, spec.eventId);
        if (parsed) {
          return { ...parsed, source_url: target, reader_url: readerUrl, attempts: attemptsMade.concat([{ attempt: i + 1, ok: true }]) };
        }
        attemptsMade.push({ attempt: i + 1, ok: true, parsed: false });
      } catch (e) {
        attemptsMade.push({ attempt: i + 1, error: String((e as Error)?.message ?? e).slice(0, 120) });
      }
      await new Promise((res) => setTimeout(res, 1000 * (i + 1)));
    }
  }

  // League/week-page fallback (observed to carry moneylines when the event
  // page does not). Cached across rows for the same page.
  for (const path of dkFallbackPaths({ league: spec.league, source: spec.source })) {
    if (Date.now() > deadline) { attemptsMade.push({ fallback: path, skipped: "deadline" }); break; }
    const pageUrl = `https://sportsbook.draftkings.com/${path}`;
    let text = weekCacheGet(path);
    let readerUrl = `cached:${path}`;
    if (!text) {
      // Query-less targets need '?' before the cache-buster: appending '&cb='
      // would become part of the PATH and DK would serve a 404 page (observed
      // live 2026-12-17T16:40Z: both fallbacks fetched ok, parsed:false).
      const sep = pageUrl.includes('?') ? '&' : '?';
      readerUrl = `https://r.jina.ai/${pageUrl}${sep}cb=${Date.now()}`;
      try {
        const r = await fetch(readerUrl, { signal: AbortSignal.timeout(timeoutMs) });
        if (!r.ok) { attemptsMade.push({ fallback: path, http: r.status }); continue; }
        text = await r.text();
        WEEK_CACHE.set(path, { text, at: Date.now() });
      } catch (e) {
        attemptsMade.push({ fallback: path, error: String((e as Error)?.message ?? e).slice(0, 120) });
        continue;
      }
    }
    const parsed = parseWeekPage(text, spec.slug, spec.eventId);
    if (parsed) {
      return { ...parsed, source_url: pageUrl, reader_url: readerUrl,
        attempts: attemptsMade.concat([{ fallback: path, ok: true, layout: parsed.layout }]) };
    }
    attemptsMade.push({ fallback: path, ok: true, parsed: false });
  }
  return { null: true, source_url: target, attempts: attemptsMade };
}

// ---------- engine (ported from relay/execute.js) ----------
function takerFeePerContract(p: number): number { return 0.07 * p * (1 - p); }
function ceilCents(x: number): number { return Math.ceil(Math.round(x * 10000) / 100) / 100; }
function sizeFor(price: number, askSize: number): number {
  return Math.min(MAX_CONTRACTS, Math.floor(MAX_ORDER_USD / price), Math.floor(Number(askSize) || 0));
}
function orderId(eventTicker: string, team: string, side: string, day: string): string {
  return `xv1:${eventTicker}:${team}:${side}:${day}`;
}
function marketForTeam(eventTicker: string, team: string, markets: Record<string, unknown>[]): Record<string, unknown> | null {
  return markets.find((m) => m.ticker === `${eventTicker}-${team}`) || null;
}

interface Candidate {
  kind: "YES" | "NO"; team: string; ticker: string; price: number; size: number;
  p_dk: number; edge_net: number; side: "bid" | "ask"; limit: number;
}
interface EventRec {
  event_ticker: string; occurrence_datetime?: string;
  markets?: Array<Record<string, unknown>>;
}

function evaluateCandidates(
  ev: EventRec, row: { away: string; home: string }, dk: DkParsed, now: number,
): { event_ticker: string; candidates: Candidate[]; notes: string[]; devig?: unknown; dk?: unknown } {
  const out: { event_ticker: string; candidates: Candidate[]; notes: string[]; devig?: unknown; dk?: unknown } = {
    event_ticker: ev.event_ticker, candidates: [], notes: [],
  };
  const markets = ev.markets || [];
  const occ = Date.parse(ev.occurrence_datetime || (markets[0]?.occurrence_datetime as string) || "0");
  if (!(occ > now + PREGAME_BUFFER_S * 1000)) {
    out.notes.push("in_play_or_started");
    return out;
  }
  const pm = deVig(dk.away_ml, dk.home_ml);
  if (!pm) { out.notes.push("devig_failed"); return out; }
  out.devig = pm;
  out.dk = { away_ml: dk.away_ml, home_ml: dk.home_ml, layout: dk.layout };

  for (const side of ["away", "home"] as const) {
    const team = side === "away" ? row.away : row.home;
    const m = marketForTeam(ev.event_ticker, team, markets);
    if (!m || m.status !== "active") { out.notes.push(`no_market:${team}`); continue; }
    const yesAsk = Number(m.yes_ask_dollars);
    const noAsk = Number(m.no_ask_dollars);
    const yesSize = Number(m.yes_ask_size_fp || 0);
    // NO-side depth: a NO buy at no_ask matches resting YES bids, so the
    // available size is yes_bid_size_fp (no_ask = 1 - yes_bid, verified on a
    // verbatim capture: data/demo_exec/capture_kxnbagame_2026-12-17T1553Z.json).
    // Audit 2026-12-18 (arena-416b549b): sizing NO off yes_ask_size_fp was
    // reading the wrong side of the book.
    const yesBidSize = Number(m.yes_bid_size_fp || 0);
    if (!(yesAsk >= PRICE_BAND[0] && yesAsk <= PRICE_BAND[1])) { out.notes.push(`band:${team}`); continue; }
    const p = pm[side];

    const edgeYes = p - yesAsk - takerFeePerContract(yesAsk);
    if (edgeYes >= NET_THRESHOLD) {
      const c = sizeFor(yesAsk, yesSize);
      if (c >= 1 && yesSize >= MIN_BOOK) {
        out.candidates.push({ kind: "YES", team, ticker: m.ticker as string, price: yesAsk, size: c,
          p_dk: p, edge_net: Number(edgeYes.toFixed(4)), side: "bid", limit: yesAsk });
      } else out.notes.push(`size_yes:${team}:${c}`);
    }
    const edgeNo = (1 - p) - noAsk - takerFeePerContract(noAsk);
    if (edgeNo >= NET_THRESHOLD) {
      const c = sizeFor(noAsk, yesBidSize);
      if (c >= 1 && yesBidSize >= MIN_BOOK) {
        out.candidates.push({ kind: "NO", team, ticker: m.ticker as string, price: noAsk, size: c,
          p_dk: p, edge_net: Number(edgeNo.toFixed(4)), side: "ask", limit: Number((1 - noAsk).toFixed(4)) });
      } else out.notes.push(`size_no:${team}:${c}`);
    }
  }
  return out;
}

// eslint-disable-next-line no-explicit-any
async function runExecute(opts: { dryRun?: boolean; maxFetches?: number } = {}): Promise<Record<string, any>> {
  const dryRun = Boolean(opts.dryRun);
  const maxFetches = Math.min(Math.max(opts.maxFetches ?? MAX_DK_FETCHES_PER_CYCLE, 1), MAX_DK_FETCHES_PER_CYCLE);
  const now = Date.now();
  const report: Record<string, any> = {
    ok: false, mode: "kalshi-demo-signed", dry_run: dryRun,
    executed_at: new Date(now).toISOString(),
    strategy: { id: STRATEGY_ID, preregistration: PREREG,
      demo_rule: "net edge >= 0.05 after taker fee, <= 10 contracts, <= $10, pre-game only, one order per market per day" },
    host: "supabase-edge",
    gates: {}, candidates: [], refusals: [], dk: [], ordered: null,
  };

  report.gates.trades_enabled = tradesEnabled();
  report.gates.credentials_configured = configured();
  if (!report.gates.trades_enabled || !report.gates.credentials_configured) {
    report.refusals.push("gate_trades_or_credentials");
    return report;
  }

  const bal = await call("GET", "/portfolio/balance");
  report.gates.balance_http = bal.status;
  const balance = Number((bal.json as Record<string, unknown>) &&
    (((bal.json as Record<string, unknown>).available_balance ?? (bal.json as Record<string, unknown>).balance)));
  report.gates.balance_ok = bal.status === 200 && Number.isFinite(balance) && balance >= MAX_ORDER_USD;
  if (!report.gates.balance_ok) report.refusals.push(`balance:${bal.status}:${Number.isFinite(balance) ? balance : "na"}`);

  const posRes = await fetchAllPages("/portfolio/positions", "positions");
  report.gates.positions_http = posRes.status;
  report.gates.positions_pages = posRes.pages;
  const openContracts = posRes.items.reduce((s, p) =>
    s + Number((p.position as Record<string, unknown>)?.open_count ?? p.open_count ?? 0), 0);
  report.gates.open_contracts = openContracts;
  report.gates.positions_cap_ok = posRes.ok && openContracts < MAX_OPEN_CONTRACTS;
  if (!report.gates.positions_cap_ok) report.refusals.push(`positions_cap:${posRes.ok ? openContracts : `http:${posRes.status}`}`);

  const ordRes = await fetchAllPages("/portfolio/orders", "orders");
  report.gates.orders_http = ordRes.status;
  report.gates.orders_pages = ordRes.pages;
  if (!ordRes.ok) {
    // Fail closed: without the full order history the one-order-per-market
    // dedup set is incomplete, so no candidate may be evaluated for submission.
    report.refusals.push(`orders_http:${ordRes.status}${ordRes.truncated ? ":truncated" : ""}`);
    report.ok = true;
    return report;
  }
  const existingIds = new Set(ordRes.items.map((o) => String(o.client_order_id ?? "")));

  const series = ["KXNBAGAME", "KXNFLGAME", "KXNCAAFGAME"];
  const eventsByTicker: Record<string, EventRec> = {};
  for (const s of series) {
    const r = await call("GET", `/events?series_ticker=${s}&status=open&with_nested_markets=true&limit=100`, undefined, { auth: false });
    for (const e of (((r.json as Record<string, unknown>)?.events as EventRec[]) || [])) eventsByTicker[e.event_ticker] = e;
    report.gates[`universe_${s}`] = r.status;
  }

  const rows = DK_EVENT_MAP.rows
    .filter((r: { kalshi_event: string }) => eventsByTicker[r.kalshi_event])
    .map((r: Record<string, unknown>) => ({ row: r, event: eventsByTicker[r.kalshi_event as string] }))
    .filter(({ event }: { event: EventRec }) => {
      const occ = Date.parse(event.occurrence_datetime || (event.markets?.[0]?.occurrence_datetime as string) || "0");
      return occ > now + PREGAME_BUFFER_S * 1000;
    })
    .sort((a: { event: EventRec }, b: { event: EventRec }) =>
      Date.parse(a.event.occurrence_datetime || (a.event.markets?.[0]?.occurrence_datetime as string) || "0") -
      Date.parse(b.event.occurrence_datetime || (b.event.markets?.[0]?.occurrence_datetime as string) || "0"));

  let dkFetches = 0;
  const day = new Date(now).toISOString().slice(0, 10);
  const deadline = now + DK_CYCLE_BUDGET_MS;
  for (const { row, event } of rows) {
    if (dkFetches >= maxFetches) break;
    if (Date.now() > deadline) { report.refusals.push("dk_cycle_budget_exhausted"); break; }
    const alreadyOrdered = [...existingIds].some((id) => id.startsWith(`xv1:${event.event_ticker}:`));
    if (alreadyOrdered) { report.refusals.push(`already_ordered_today:${event.event_ticker}`); continue; }
    dkFetches++;
    // NFL event pages systematically render without odds values (fixture
    // dk_nfl_render_failure; execute-dry 2026-12-17T1554Z parsed:false x3), so
    // skip straight to the observed league/week-page channel for NFL rows.
    const dk = await fetchDkMoneyline(
      { slug: row.dk_slug as string, eventId: row.dk_event_id as string,
        awayAnchor: row.dk_away_anchor as string, homeAnchor: row.dk_home_anchor as string,
        league: row.league as string, source: row.dk_source as string,
        // NCAAF event pages have systematically rendered without parseable
        // odds since 2026-12-17T1554Z (execute-dry attempts parsed:false x2-x3
        // every cycle) while the league/week page parses (week_page_v1 observed
        // 2026-12-18T02:22Z and 02:24Z). Same channel fix class as the NFL
        // skip above — signal, thresholds, universe and sizing are untouched.
        skipEventPage: row.league === "NFL" || row.league === "NCAAF" },
      { deadline },
    );
    report.dk.push({ event: event.event_ticker, dk_event: row.dk_event_id,
      result: dk.null ? "no_signal" : dk.layout, attempts: dk.attempts });
    if (dk.null) { report.refusals.push(`dk_render:${event.event_ticker}`); continue; }
    const ev = evaluateCandidates(event, row as { away: string; home: string }, dk as DkParsed, now);
    report.candidates.push(ev);
  }

  const all = report.candidates.flatMap((c: { candidates: Candidate[]; event_ticker: string }) =>
    c.candidates.map((x) => ({ ...x, event_ticker: c.event_ticker })));
  all.sort((a: Candidate & { event_ticker: string }, b: Candidate & { event_ticker: string }) =>
    (b.edge_net - a.edge_net) || (a.kind === "YES" ? -1 : 1));
  const pick = all[0] || null;
  report.gates.signal_present = Boolean(pick);
  if (!pick) { report.refusals.push("no_qualifying_signal"); report.ok = true; return report; }
  if (!report.gates.balance_ok || !report.gates.positions_cap_ok) { report.ok = true; return report; }
  // Cap must hold for current PLUS proposed exposure (audit 2026-12-18:
  // testing only the current count let open=29 + size=10 reach 39 > 30).
  if (openContracts + pick.size > MAX_OPEN_CONTRACTS) {
    report.refusals.push(`positions_cap_proposed:${openContracts}+${pick.size}`);
    report.ok = true;
    return report;
  }

  const cid = orderId(pick.event_ticker, pick.team, pick.kind, day);
  const body = {
    ticker: pick.ticker,
    client_order_id: cid,
    side: pick.side,
    count: pick.size.toFixed(2),
    price: pick.limit.toFixed(4),
    // Marketable limit that must cross now: IOC fills what the book can take
    // and cancels the rest, so no order can rest into game time (audit
    // 2026-12-18 GTC finding). Enum verified in-repo against the v2 schema
    // tests (tests/test_kalshi_v2_schema.py, tests/test_kalshi_order_schema.py).
    time_in_force: "immediate_or_cancel",
    self_trade_prevention_type: "taker_at_cross",
    post_only: false,
    cancel_order_on_pause: false,
    reduce_only: false,
    subaccount: 0,
    exchange_index: 0,
  };
  report.ordered = { ...pick, client_order_id: cid, request: body };

  if (dryRun) { report.ok = true; report.mode = "dry-run"; return report; }

  const placed = await call("POST", "/portfolio/events/orders", body);
  report.order_response = { status: placed.status, body: placed.json || placed.text };
  report.ok = placed.status === 201;
  if (!report.ok) report.refusals.push(`order_rejected:${placed.status}`);
  return report;
}

// ---------- router ----------
function corsHeaders(origin: string | null): Record<string, string> {
  const allow = origin && (ALLOWED_ORIGINS.includes("*") || ALLOWED_ORIGINS.includes(origin))
    ? origin : ALLOWED_ORIGINS.includes("*") ? "*" : "";
  const h: Record<string, string> = {
    "access-control-allow-headers": "x-relay-token, authorization, content-type",
    "access-control-allow-methods": "GET, POST, OPTIONS",
    vary: "Origin",
  };
  if (allow) h["access-control-allow-origin"] = allow;
  return h;
}
function json(req: Request, status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...corsHeaders(req.headers.get("origin")), "content-type": "application/json; charset=utf-8" },
  });
}

Deno.serve(async (req: Request): Promise<Response> => {
  const url = new URL(req.url);
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: corsHeaders(req.headers.get("origin")) });
  const action = url.searchParams.get("action") || "health";
  // execute is the only state-changing action: POST only (audit 2026-12-18:
  // a GET route is reachable by links, crawlers and prefetchers).
  if (action === "execute" && req.method !== "POST") {
    return json(req, 405, {
      error: "execute requires POST",
      hint: 'POST JSON {"dry_run":true} or {"dry_run":false,"max":1}; GET is read-only',
    });
  }
  if (action !== "execute" && req.method !== "GET") return json(req, 405, { error: "GET only (execute uses POST)" });

  if (action === "health") {
    return json(req, 200, {
      ok: true, service: "zencoryx3-kalshi-demo-relay", environment: "demo", host: "supabase-edge",
      base_url: DEMO_BASE, key_configured: configured(), trades_enabled: tradesEnabled(),
      strategy: STRATEGY_ID, preregistration: PREREG,
      time: new Date().toISOString(),
      docs: "https://docs.kalshi.com/getting_started/api_environments",
    });
  }

  // Diagnostic: always HTTP 200 so status codes from upstreams are visible.
  if (action === "probe") {
    const out: Record<string, unknown> = { time: new Date().toISOString() };
    try {
      const r = await call("GET", "/markets?limit=1&status=open", undefined, { auth: false });
      out.public_markets = { http: r.status, body: JSON.stringify(r.json ?? r.text).slice(0, 160) };
    } catch (e) { out.public_markets = { error: String((e as Error)?.message ?? e) }; }
    try {
      const b = await call("GET", "/portfolio/balance");
      out.signed_balance = { http: b.status, body: JSON.stringify(b.json ?? b.text).slice(0, 300) };
    } catch (e) { out.signed_balance = { error: String((e as Error)?.message ?? e) }; }
    return json(req, 200, out);
  }

  try {
    const PUBLIC = ["markets", "market", "events", "orderbook"];
    if (PUBLIC.includes(action)) {
      if (action === "markets") {
        const series = (url.searchParams.get("series") || "").replace(/[^A-Za-z0-9_-]/g, "");
        const status = (url.searchParams.get("status") || "open").replace(/[^a-z]/g, "");
        const limit = Math.min(Number(url.searchParams.get("limit") || 100) || 100, 200);
        const q = `/markets?limit=${limit}&status=${status}` + (series ? `&series_ticker=${series}` : "");
        const out = await call("GET", q, undefined, { auth: false });
        return json(req, out.status, out.json || { error: "upstream", text: out.text });
      }
      if (action === "events") {
        const series = (url.searchParams.get("series") || "KXNBAGAME").replace(/[^A-Za-z0-9_-]/g, "");
        const status = (url.searchParams.get("status") || "open").replace(/[^a-z]/g, "");
        const limit = Math.min(Number(url.searchParams.get("limit") || 20) || 20, 200);
        const nested = url.searchParams.get("nested") === "1" ? "&with_nested_markets=true" : "";
        const out = await call("GET", `/events?series_ticker=${series}&status=${status}${nested}&limit=${limit}`, undefined, { auth: false });
        return json(req, out.status, out.json || { error: "upstream", text: out.text });
      }
      const ticker = (url.searchParams.get("ticker") || "").replace(/[^A-Za-z0-9._~-]/g, "");
      if (!ticker) return json(req, 400, { error: "ticker required" });
      const path = action === "market" ? `/markets/${ticker}` : `/markets/${ticker}/orderbook`;
      const out = await call("GET", path, undefined, { auth: false });
      return json(req, out.status, out.json || { error: "upstream", text: out.text });
    }

    if (action === "execute") {
      // POST only; token enforced when configured (fail-open only while no
      // XV3_RELAY_TOKEN exists, and every report then says so via auth_mode).
      if (tokenConfigured() && !tokenOk(req)) {
        return json(req, 401, { error: "relay_token_required", hint: "x-relay-token header or Authorization: Bearer" });
      }
      let body: Record<string, unknown> = {};
      if (req.method === "POST") {
        try { body = (await req.json()) as Record<string, unknown>; } catch { body = {}; }
      }
      // Fail closed to DRY: live placement requires an explicit body
      // {"dry_run": false} (prereg risk control dry_run_default_until_
      // first_verified_cycle; audit 2026-12-18 "default can reach the order POST").
      const explicitLive = body.dry_run === false || body.dry_run === "0";
      const dryRun = !explicitLive;
      // max=N caps DraftKings renders this run (1..3) so a cycle fits within
      // caller timeouts; the daily dedupe gate still applies afterwards.
      const maxFetches = Math.min(Math.max(Number(body.max || url.searchParams.get("max")) || MAX_DK_FETCHES_PER_CYCLE, 1), MAX_DK_FETCHES_PER_CYCLE);
      const result = await runExecute({ dryRun, maxFetches });
      result.auth_mode = tokenConfigured() ? "token" : "unauthenticated_token_unset";
      return json(req, 200, result);
    }

    const PRIVATE = ["balance", "positions", "orders", "fills", "settlements"];
    if (PRIVATE.includes(action)) {
      if (!configured()) return json(req, 503, { error: "relay_not_configured" });
      if (!tokenOk(req)) return json(req, 401, { error: "relay_token_required", hint: "x-relay-token header or Authorization: Bearer" });
      const limit = Math.min(Number(url.searchParams.get("limit") || 50) || 50, 200);
      const path = action === "balance" ? "/portfolio/balance"
        : action === "positions" ? "/portfolio/positions"
        : action === "fills" ? `/portfolio/fills?limit=${limit}`
        : action === "settlements" ? `/portfolio/settlements?limit=${limit}`
        : `/portfolio/orders?limit=${limit}`;
      const out = await call("GET", path);
      return json(req, out.status, { upstream_status: out.status, action, data: out.json || out.text });
    }

    return json(req, 400, { error: "unknown action", allowed: ["health", "execute", ...PUBLIC, ...PRIVATE] });
  } catch (e) {
    return json(req, 502, { error: "upstream_unavailable", detail: String((e as Error)?.message ?? e) });
  }
});
