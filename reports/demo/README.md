# Demo trading report — Kalshi demo exchange

Generated: 2026-12-19T17:56:17Z · strategy `kalshi_jump_reversion_v2` ([frozen spec](data/strategies/kalshi_jump_reversion_v2.json)) · data class: **OBSERVED** (live exchange snapshots only)

## Account & connectivity

| Item | Value | Source |
|---|---|---|
| Demo API reachable | True (HTTP 200) | [exchange status](https://external-api.demo.kalshi.co/trade-api/v2/exchange/status) |
| Auth (signed balance) | True | [API keys docs](https://docs.kalshi.com/getting_started/api_keys) |
| Balance | 4992.9658 (499296¢) | [GET /portfolio/balance](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/balance) |
| Portfolio value | 811¢ | same |

## Trades

| # | Placed (UTC) | Topic | Ticker | Jump | Side | Price | Order id | Status | Result | PnL $ | Source |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2026-12-17T03:57:35Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5` | -12.0¢/3.08min | yes | 89.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5) |
| 2 | 2026-12-17T04:00:41Z | KXITFMATCH | `KXITFMATCH-26DEC16CHAMUE-CHA` | -14.0¢/3.12min | yes | 28.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXITFMATCH-26DEC16CHAMUE-CHA) |
| 3 | 2026-12-17T04:03:47Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5` | -12.0¢/3.1min | yes | 89.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5) |
| 4 | 2026-12-17T04:03:47Z | KXITFMATCH | `KXITFMATCH-26DEC16CHAMUE-MUE` | -18.0¢/3.1min | yes | 54.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXITFMATCH-26DEC16CHAMUE-MUE) |
| 5 | 2026-12-17T04:10:00Z | KXDEMOFUTHOURLY | `KXDEMOFUTHOURLY-26DEC17H05-UP` | -30.0¢/3.1min | yes | 99.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXDEMOFUTHOURLY-26DEC17H05-UP) |
| 6 | 2026-12-17T04:10:00Z | KXNHLSPREAD | `KXNHLSPREAD-26DEC16NYICOL-COL4` | -19.0¢/3.1min | yes | 8.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNHLSPREAD-26DEC16NYICOL-COL4) |
| 7 | 2026-12-17T04:35:25Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-LALZWILLIAMS11-5` | -12.0¢/25.7min | yes | 52.0¢ | 01a28248-96c8-77cd-bf95-26bb7b63227c | settled | no | -0.54 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-LALZWILLIAMS11-5) |
| 8 | 2026-12-17T04:38:14Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5` | -12.0¢/2.83min | yes | 89.0¢ | 01a2824b-2af0-702b-a563-9ea7b878cc08 | settled | yes | 0.1 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5) |
| 9 | 2026-12-17T04:41:03Z | KXITFWMATCH | `KXITFWMATCH-26DEC16LINAPI-LIN` | -13.0¢/2.82min | yes | 48.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXITFWMATCH-26DEC16LINAPI-LIN) |
| 10 | 2026-12-17T16:58:33Z | KXBTC1M | `KXBTC1M-R-27JAN2209-T45590.79` | -91.0¢/3.65min | yes | 92.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXBTC1M-R-27JAN2209-T45590.79) |
| 11 | 2026-12-17T17:05:51Z | KXBTC1M | `KXBTC1M-M-27JAN2209-T50149.87` | -96.0¢/3.65min | yes | 97.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXBTC1M-M-27JAN2209-T50149.87) |
| 12 | 2026-12-17T17:09:30Z | KXDEMOFUTHOURLY | `KXDEMOFUTHOURLY-26DEC17H18-UP` | -10.0¢/3.65min | yes | 95.0¢ | 01a284fa-f910-74fb-8cbf-cb9f73bbe722 | settled | yes | 0.04 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXDEMOFUTHOURLY-26DEC17H18-UP) |
| 13 | 2026-12-17T17:09:31Z | KXBTC1M | `KXBTC1M-R-27JAN2209-T45590.79` | -91.0¢/3.65min | yes | 92.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXBTC1M-R-27JAN2209-T45590.79) |
| 14 | 2026-12-17T17:16:55Z | KXINXU | `KXINXU-26DEC17H1600-T7169.9999` | -13.0¢/7.6min | yes | 44.0¢ | 01a28501-c358-7f3f-8aa4-eadf4f2af59a | settled | yes | 0.54 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXINXU-26DEC17H1600-T7169.9999) |
| 15 | 2026-12-17T15:44:01.3489Z | KXINDSLTOTAL | `KXINDSLTOTAL-26DEC17BFCEB-7` | None¢/Nonemin | yes | None¢ | 01a284ac-b5e8-72d1-8c20-c5188a4ff782 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXINDSLTOTAL-26DEC17BFCEB-7) |
| 16 | 2026-12-17T15:44:01.038916Z | KXINDSLTOTAL | `KXINDSLTOTAL-26DEC17BFCEB-8` | None¢/Nonemin | yes | None¢ | 01a284ac-b5e8-79cd-8ce2-9661ea2833be | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXINDSLTOTAL-26DEC17BFCEB-8) |
| 17 | 2026-12-17T07:14:08.970749Z | KXAAAGASW | `KXAAAGASW-26DEC21-3.3400` | None¢/Nonemin | yes | None¢ | 01a282d9-e600-7024-b5b7-f49c8f5eddb3 | resting | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXAAAGASW-26DEC21-3.3400) |
| 18 | 2026-12-17T05:48:58.945508Z | KXNHLGOAL | `KXNHLGOAL-26DEC16SJVGK-VGKMMARNER93-1` | None¢/Nonemin | yes | None¢ | 01a2828b-ed10-71b8-9336-092f08db5ea4 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNHLGOAL-26DEC16SJVGK-VGKMMARNER93-1) |
| 19 | 2026-12-17T05:48:58.702505Z | KXNHLGOAL | `KXNHLGOAL-26DEC16SJVGK-VGKRANDERSSON4-1` | None¢/Nonemin | yes | None¢ | 01a2828b-ed10-72d5-8ed8-6e11aa1694dc | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNHLGOAL-26DEC16SJVGK-VGKRANDERSSON4-1) |
| 20 | 2026-12-17T05:48:58.456626Z | KXNHLGOAL | `KXNHLGOAL-26DEC16SJVGK-VGKRLAVOIE36-1` | None¢/Nonemin | yes | None¢ | 01a2828b-ed10-7fb0-a4e4-e3a0d7b91dea | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNHLGOAL-26DEC16SJVGK-VGKRLAVOIE36-1) |
| 21 | 2026-12-17T05:48:58.186402Z | KXNHLGOAL | `KXNHLGOAL-26DEC16SJVGK-VGKTHERTL48-2` | None¢/Nonemin | yes | None¢ | 01a2828b-ed10-7813-8b4a-c4714db76ad4 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNHLGOAL-26DEC16SJVGK-VGKTHERTL48-2) |
| 22 | 2026-12-17T05:48:57.698108Z | KXNHLGOAL | `KXNHLGOAL-26DEC16SJVGK-VGKJLAUZON5-2` | None¢/Nonemin | yes | None¢ | 01a2828b-e928-7619-b214-b7f80d4b2974 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNHLGOAL-26DEC16SJVGK-VGKJLAUZON5-2) |
| 23 | 2026-12-17T05:24:35.607644Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-MINLBALL1-30` | None¢/Nonemin | yes | None¢ | 01a28275-9a38-7e4a-ae4a-2b007d9ab724 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINLBALL1-30) |
| 24 | 2026-12-17T05:24:35.42957Z | KXNBATOTAL | `KXNBATOTAL-26DEC16LALMIN-254` | None¢/Nonemin | yes | None¢ | 01a28275-9a38-7367-9512-b984459ba222 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBATOTAL-26DEC16LALMIN-254) |
| 25 | 2026-12-17T05:24:35.248584Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-LALLDONCIC77-45` | None¢/Nonemin | yes | None¢ | 01a28275-9a38-7a35-aaee-acdb67241aca | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-LALLDONCIC77-45) |
| 26 | 2026-12-17T05:24:35.069021Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-LALLDONCIC77-50` | None¢/Nonemin | yes | None¢ | 01a28275-9a38-7b5b-89bc-8484a661bd6b | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-LALLDONCIC77-50) |
| 27 | 2026-12-17T05:24:34.896893Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-MINADOSUNMU13-30` | None¢/Nonemin | yes | None¢ | 01a28275-9650-7e3e-b2c1-a8c17b7c3d33 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINADOSUNMU13-30) |
| 28 | 2026-12-17T05:14:22.596425Z | KXNBAGAME | `KXNBAGAME-26DEC16LALMIN-MIN` | None¢/Nonemin | yes | None¢ | 01a2826c-3fb0-7594-ac23-c42f8ed56601 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16LALMIN-MIN) |
| 29 | 2026-12-17T05:14:22.153289Z | KXNBAGAME | `KXNBAGAME-26DEC16LALMIN-LAL` | None¢/Nonemin | yes | None¢ | 01a2826c-3fb0-7e78-8e3f-31e163f5e458 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16LALMIN-LAL) |
| 30 | 2026-12-17T05:07:08.1698Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-LALQGRIMES5-15` | None¢/Nonemin | yes | None¢ | 01a28265-a060-7606-b82e-00b3349b2511 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-LALQGRIMES5-15) |
| 31 | 2026-12-17T05:01:27.362514Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-MINLBALL1-30` | None¢/Nonemin | yes | None¢ | 01a28260-6c58-7452-9360-3cbe5252c229 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINLBALL1-30) |
| 32 | 2026-12-17T05:01:27.264491Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-LALLDONCIC77-45` | None¢/Nonemin | yes | None¢ | 01a28260-6c58-74de-99a3-180e2b935f26 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-LALLDONCIC77-45) |
| 33 | 2026-12-17T05:01:27.162499Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-LALLDONCIC77-50` | None¢/Nonemin | yes | None¢ | 01a28260-6c58-70da-a978-b0eeea6b0071 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-LALLDONCIC77-50) |
| 34 | 2026-12-17T05:01:27.064587Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-MINADOSUNMU13-30` | None¢/Nonemin | yes | None¢ | 01a28260-6c58-7073-af7b-445c11308575 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINADOSUNMU13-30) |
| 35 | 2026-12-17T04:26:05.909575Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-MINTLYLES41-10` | None¢/Nonemin | yes | None¢ | 01a28240-0b48-7f58-9fd1-44241207e881 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINTLYLES41-10) |
| 36 | 2026-12-17T04:26:05.732605Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-LALQGRIMES5-5` | None¢/Nonemin | yes | None¢ | 01a28240-0b48-71ab-8f38-ea461ec1dd7d | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-LALQGRIMES5-5) |
| 37 | 2026-12-17T04:26:05.555736Z | KXQUICKSETTLE | `KXQUICKSETTLE-16DEC26H2330-2` | None¢/Nonemin | yes | None¢ | 01a28240-0b48-7738-840d-fb612d71a893 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXQUICKSETTLE-16DEC26H2330-2) |
| 38 | 2026-12-17T04:23:01.774796Z | KXDEMOFUTHOURLY | `KXDEMOFUTHOURLY-26DEC17H05-UP` | None¢/Nonemin | yes | None¢ | 01a2823d-3c88-79c6-b828-272be8489214 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXDEMOFUTHOURLY-26DEC17H05-UP) |
| 39 | 2026-12-17T04:19:58.348119Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5` | None¢/Nonemin | yes | None¢ | 01a2823a-71b0-74b1-8ba9-14fea7001a93 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5) |
| 40 | 2026-12-17T03:55:03.057197Z | KXNBAGAME | `KXNBAGAME-26DEC16NYKNOP-NOP` | None¢/Nonemin | yes | None¢ | 01a28223-a1d8-7b06-a263-162aef916e5c | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16NYKNOP-NOP) |
| 41 | 2026-12-17T03:55:02.650572Z | KXNBAGAME | `KXNBAGAME-26DEC16NYKNOP-NOP` | None¢/Nonemin | yes | None¢ | 01a28223-9df0-715b-9418-ee6244f6f6a7 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16NYKNOP-NOP) |
| 42 | 2026-12-17T03:19:50.568905Z | KXNBAGAME | `KXNBAGAME-26DEC16MIAMEM-MIA` | None¢/Nonemin | yes | None¢ | 01a28203-63f0-78c1-bd68-360bf75ba2ef | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16MIAMEM-MIA) |
| 43 | 2026-12-17T03:19:50.113543Z | KXNBAGAME | `KXNBAGAME-26DEC16MIAMEM-MEM` | None¢/Nonemin | yes | None¢ | 01a28203-63f0-7dcf-9cb3-546da81637a0 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16MIAMEM-MEM) |
| 44 | 2026-12-17T02:50:25.09416Z | KXNBAGAME | `KXNBAGAME-26DEC16WASBOS-WAS` | None¢/Nonemin | yes | None¢ | 01a281e8-7568-7a91-8742-61ea66daea06 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16WASBOS-WAS) |
| 45 | 2026-12-17T02:50:24.636547Z | KXNBAGAME | `KXNBAGAME-26DEC16WASBOS-BOS` | None¢/Nonemin | yes | None¢ | 01a281e8-7180-797f-9c4f-9665c2eb5864 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16WASBOS-BOS) |
| 46 | 2026-12-17T02:44:00.250286Z | KXNBAGAME | `KXNBAGAME-26DEC18LALMIN-LAL` | None¢/Nonemin | yes | None¢ | 01a281e2-9580-7eff-bb4b-d8a8ee5d6bc3 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC18LALMIN-LAL) |
| 47 | 2026-12-17T02:43:59.79101Z | KXNBAGAME | `KXNBAGAME-26DEC16WASBOS-BOS` | None¢/Nonemin | yes | None¢ | 01a281e2-9198-7acb-adff-04a41fdf91cd | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16WASBOS-BOS) |
| 48 | 2026-12-17T02:37:35.701538Z | KXNBAGAME | `KXNBAGAME-26DEC16DALBKN-DAL` | None¢/Nonemin | yes | None¢ | 01a281dc-b598-76d8-9547-c09010fd5ef2 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16DALBKN-DAL) |
| 49 | 2026-12-17T02:37:35.219356Z | KXNBAGAME | `KXNBAGAME-26DEC16DALBKN-BKN` | None¢/Nonemin | yes | None¢ | 01a281dc-b598-70c1-a8eb-7d5b9769e5df | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16DALBKN-BKN) |
| 50 | 2026-12-17T02:18:38.333955Z | KXNBAGAME | `KXNBAGAME-26DEC16SASTOR-TOR` | None¢/Nonemin | yes | None¢ | 01a281cb-5c30-72b3-b26c-768c5094b709 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16SASTOR-TOR) |
| 51 | 2026-12-17T02:18:37.86398Z | KXNBAGAME | `KXNBAGAME-26DEC16SASTOR-SAS` | None¢/Nonemin | yes | None¢ | 01a281cb-5848-7c20-86b4-e5b8d090b9d1 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16SASTOR-SAS) |
| 52 | 2026-12-17T02:12:18.412686Z | KXNBAGAME | `KXNBAGAME-26DEC16UTACHI-UTA` | None¢/Nonemin | yes | None¢ | 01a281c5-8fd0-7946-ac35-1b98973d470c | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16UTACHI-UTA) |
| 53 | 2026-12-17T02:12:18.007176Z | KXNBAGAME | `KXNBAGAME-26DEC16UTACHI-CHI` | None¢/Nonemin | yes | None¢ | 01a281c5-8fd0-7d97-8412-5766c93e71dc | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16UTACHI-CHI) |
| 54 | 2026-12-17T02:12:17.601457Z | KXNBAGAME | `KXNBAGAME-26DEC16SACOKC-SAC` | None¢/Nonemin | yes | None¢ | 01a281c5-8be8-7ba7-826e-4f96397cc269 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16SACOKC-SAC) |
| 55 | 2026-12-17T02:12:17.1958Z | KXNBAGAME | `KXNBAGAME-26DEC16SACOKC-OKC` | None¢/Nonemin | yes | None¢ | 01a281c5-8be8-7b65-a968-138f02e90827 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16SACOKC-OKC) |
| 56 | 2026-12-17T01:53:50.687756Z | KXNBAGAME | `KXNBAGAME-26DEC16PHXDET-PHX` | None¢/Nonemin | yes | None¢ | 01a281b4-a7b0-7ce3-8a31-0569d3fd6015 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16PHXDET-PHX) |
| 57 | 2026-12-17T01:53:50.262342Z | KXNBAGAME | `KXNBAGAME-26DEC16PHXDET-DET` | None¢/Nonemin | yes | None¢ | 01a281b4-a7b0-7b82-b497-db712bd54b74 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16PHXDET-DET) |
| 58 | 2026-12-17T01:48:09.049361Z | KXNBAGAME | `KXNBAGAME-26DEC16MILHOU-MIL` | None¢/Nonemin | yes | None¢ | 01a281af-73a8-7465-b888-04a04ab703e4 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16MILHOU-MIL) |
| 59 | 2026-12-17T01:48:08.590527Z | KXNBAGAME | `KXNBAGAME-26DEC16MILHOU-HOU` | None¢/Nonemin | yes | None¢ | 01a281af-6fc0-7c98-aa80-6946454d8a35 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16MILHOU-HOU) |
| 60 | 2026-12-17T01:48:08.133477Z | KXNBAGAME | `KXNBAGAME-26DEC16LACCHA-LAC` | None¢/Nonemin | yes | None¢ | 01a281af-6fc0-7fae-8e54-b3af516665f7 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16LACCHA-LAC) |
| 61 | 2026-12-17T01:48:07.676197Z | KXNBAGAME | `KXNBAGAME-26DEC16LACCHA-CHA` | None¢/Nonemin | yes | None¢ | 01a281af-6bd8-7371-ba17-cce7473b8e09 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16LACCHA-CHA) |
| 62 | 2026-12-17T01:48:07.218617Z | KXNBAGAME | `KXNBAGAME-26DEC16CLEORL-ORL` | None¢/Nonemin | yes | None¢ | 01a281af-6bd8-721e-a51d-554a1dee0535 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16CLEORL-ORL) |
| 63 | 2026-12-17T01:48:06.761069Z | KXNBAGAME | `KXNBAGAME-26DEC16CLEORL-CLE` | None¢/Nonemin | yes | None¢ | 01a281af-67f0-74cd-aaee-dbbbef576b0e | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16CLEORL-CLE) |
| 64 | 2026-12-17T01:05:41.376158Z | KXNBAGAME | `KXNBAGAME-26DEC16GSWIND-IND` | None¢/Nonemin | yes | None¢ | 01a28188-9288-7be0-8aee-82414e20c6af | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16GSWIND-IND) |
| 65 | 2026-12-17T01:05:40.890956Z | KXNBAGAME | `KXNBAGAME-26DEC16GSWIND-GSW` | None¢/Nonemin | yes | None¢ | 01a28188-8ea0-708b-83f9-4d52bde8744a | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16GSWIND-GSW) |
| 66 | 2026-12-16T21:19:00.870585Z | KXNBAGAME | `KXNBAGAME-26DEC16SASTOR-TOR` | None¢/Nonemin | yes | None¢ | 01a280b9-09a0-72d0-8350-a837202d4c30 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16SASTOR-TOR) |
| 67 | 2026-12-16T17:21:43.698773Z | KXNBAGAME | `KXNBAGAME-26DEC16MIAMEM-MEM` | None¢/Nonemin | yes | None¢ | 01a27fdf-cc58-7022-8dc5-fce7893fb316 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16MIAMEM-MEM) |
| 68 | 2026-12-16T16:58:20.145799Z | KXNBAGAME | `KXNBAGAME-26DEC16GSWIND-GSW` | None¢/Nonemin | yes | None¢ | 01a27fca-63e0-71cd-b6c5-8aeed4c8057d | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16GSWIND-GSW) |
| 69 | 2026-12-16T16:55:59.777837Z | KXNBAGAME | `KXNBAGAME-26DEC16SACOKC-OKC` | None¢/Nonemin | yes | None¢ | 01a27fc8-3d18-7a5f-8556-4d2e40c03494 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAGAME-26DEC16SACOKC-OKC) |
| 70 | 2026-12-15T07:16:03.340809Z | KXBTCY | `KXBTCY-27JAN0100-B37500` | None¢/Nonemin | yes | None¢ | 01a2788e-ef38-7122-8c46-a06f70b1fa2f | resting | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXBTCY-27JAN0100-B37500) |
| 71 | 2026-12-15T07:16:03.27273Z | KXBTCY | `KXBTCY-27JAN0100-B32500` | None¢/Nonemin | yes | None¢ | 01a2788e-ef38-73d0-b88e-2b7e39f19950 | resting | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXBTCY-27JAN0100-B32500) |
| 72 | 2026-12-14T23:38:33.482496Z | KXBTCY | `KXBTCY-27JAN0100-B42500` | None¢/Nonemin | yes | None¢ | 01a276ec-14a8-77cf-9665-2446a8748ed0 | resting | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXBTCY-27JAN0100-B42500) |
| 73 | 2026-12-18T22:41:07.923385Z | KXCS2GAME | `KXCS2GAME-26DEC181400HOTUBBL-BBL` | None¢/Nonemin | yes | None¢ | 01a28b50-efb8-7685-b190-6a856cf72492 | no_fill | no | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXCS2GAME-26DEC181400HOTUBBL-BBL) |
| 74 | 2026-12-18T22:39:48.385931Z | KXBTCD | `KXBTCD-26DEC1917-T46249.99` | None¢/Nonemin | yes | None¢ | 01a28b4f-bb20-7cee-8c9b-6865cc2d0b25 | resting | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXBTCD-26DEC1917-T46249.99) |
| 75 | 2026-12-18T22:39:48.28553Z | KXBTCD | `KXBTCD-26DEC1917-T46499.99` | None¢/Nonemin | yes | None¢ | 01a28b4f-bb20-7f0b-9072-58a668fe571b | resting | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXBTCD-26DEC1917-T46499.99) |
| 76 | 2026-12-18T22:54:35.688191Z | KXNCAAMBTOTAL | `KXNCAAMBTOTAL-26DEC18CSUNEV-177` | None¢/Nonemin | yes | None¢ | 01a28b5d-43f8-701e-871a-3d8ea6432884 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNCAAMBTOTAL-26DEC18CSUNEV-177) |
| 77 | 2026-12-18T23:06:16Z | KXITFWMATCH | `KXITFWMATCH-26DEC18GARCAN-CAN` | -13.0¢/3.42min | yes | 78.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXITFWMATCH-26DEC18GARCAN-CAN) |
| 78 | 2026-12-18T23:06:16Z | KXHIGHTATL | `KXHIGHTATL-26DEC19-B49.5` | -11.0¢/3.42min | yes | 56.0¢ | 01a28b67-f640-7a1d-a59c-578d7a183d71 | filled | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXHIGHTATL-26DEC19-B49.5) |
| 79 | 2026-12-18T23:09:41Z | KXITFWMATCH | `KXITFWMATCH-26DEC18GARCAN-GAR` | -15.0¢/3.4min | yes | 9.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXITFWMATCH-26DEC18GARCAN-GAR) |
| 80 | 2026-12-18T23:13:05Z | KXHIGHTEWR | `KXHIGHTEWR-26DEC19-B42.5` | -14.0¢/3.42min | yes | 78.0¢ | 01a28b6e-33e8-75e2-8e29-7917a8cc04cf | filled | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXHIGHTEWR-26DEC19-B42.5) |
| 81 | 2026-12-18T23:05:01.959053Z | KXHIGHTATL | `KXHIGHTATL-26DEC19-B49.5` | None¢/Nonemin | yes | None¢ | 01a28b66-d148-7ce6-8b2a-7589598f17e9 | resting | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXHIGHTATL-26DEC19-B49.5) |
| 82 | 2026-12-18T23:05:01.695155Z | KXDEMOFUTHOURLY | `KXDEMOFUTHOURLY-26DEC19H00-UP` | None¢/Nonemin | yes | None¢ | 01a28b66-d148-797d-a134-23507c8d0619 | no_fill | yes | 0.0 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXDEMOFUTHOURLY-26DEC19H00-UP) |
| 83 | 2026-12-18T23:01:32.880658Z | KXHIGHTPHX | `KXHIGHTPHX-26DEC19-B72.5` | None¢/Nonemin | yes | None¢ | 01a28b63-a0e0-796b-9e82-a16fd57a6752 | resting | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXHIGHTPHX-26DEC19-B72.5) |
| 84 | 2026-12-18T23:01:32.729312Z | KXHIGHTPHX | `KXHIGHTPHX-26DEC19-B74.5` | None¢/Nonemin | yes | None¢ | 01a28b63-a0e0-79fc-8776-91c860d0d3f2 | resting | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXHIGHTPHX-26DEC19-B74.5) |
| 85 | 2026-12-18T23:43:52Z | KXNCAAMBTOTAL | `KXNCAAMBTOTAL-26DEC18CSUNEV-192` | -12.0¢/17.95min | yes | 2.0¢ | 01a28b8a-62c0-7591-bc42-d2f7eec72b35 | settled | no | -0.03 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNCAAMBTOTAL-26DEC18CSUNEV-192) |
| 86 | 2026-12-18T23:47:26Z | KXQUICKSETTLE | `KXQUICKSETTLE-18DEC26H1850-2` | -40.0¢/3.55min | yes | 70.0¢ | 01a28b8d-a6b0-74d6-af34-d5ab44456e00 | settled | yes | 0.28 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXQUICKSETTLE-18DEC26H1850-2) |
| 87 | 2026-12-18T23:50:59Z | KXNFLTOTAL | `KXNFLTOTAL-26DEC25GBCHI-53` | -21.0¢/3.57min | yes | 51.0¢ | 01a28b90-e6b8-7ebe-9027-f2654108f112 | filled | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNFLTOTAL-26DEC25GBCHI-53) |
| 88 | 2026-12-18T23:50:59Z | KXNFLTOTAL | `KXNFLTOTAL-26DEC25GBCHI-29` | -15.0¢/3.57min | yes | 99.0¢ | 01a28b90-eaa0-7b9d-8a5c-79ff74cd452e | filled | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNFLTOTAL-26DEC25GBCHI-29) |

Settled: 6 · won: 4 · net PnL: **$0.39** · fees: $0.16 · open: 4 · rejected: 12

### By topic

| Topic | Settled | Won | PnL $ |
|---|---|---|---|
| KXDEMOFUTHOURLY | 1 | 1 | 0.04 |
| KXINXU | 1 | 1 | 0.54 |
| KXNBAPTS | 2 | 1 | -0.44 |
| KXNCAAMBTOTAL | 1 | 0 | -0.03 |
| KXQUICKSETTLE | 1 | 1 | 0.28 |

## Tamper-evident ledger

- entries: 173 · head `ee1534ec6c97ddc8d8381e0298bdc4ba883e39a75d107206d4aa92ae90d2a853` · recomputed locally: **VERIFIED**
- pick published before order, settlement stamped after result (chain: `data/demo/ledger.jsonl`)

## Validation gate

- `insufficient sample (6/200)` (min 200 settled bets — sample-size gate only; statistical significance is NOT established at small n)
- This report does not claim profitability; see [Flagged for review](../../flagged.html) for open items.

## Sources

- strategy: data/strategies/kalshi_jump_reversion_v2.json
- fee_schedule: https://kalshi.com/docs/kalshi-fee-schedule.pdf
- api_keys_docs: https://docs.kalshi.com/getting_started/api_keys
- create_order_docs: https://docs.kalshi.com/api-reference/order/create-order
- canvas: https://pro.kalshi.com/canvas
- demo_base: https://external-api.demo.kalshi.co/trade-api/v2
