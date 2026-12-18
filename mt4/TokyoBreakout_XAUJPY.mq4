//+------------------------------------------------------------------+
//| TokyoBreakout_XAUJPY.mq4                                          |
//| 東京ブレイク + 60日モメンタム・トレンドフィルター                 |
//|                                                                  |
//| ルール(Python検証版 tokyo_bo.py / validate_tokyo_bo_trend.py と同じ)|
//|  1. レンジ: 東京時間 00:00-06:00 UTC (9:00-15:00 JST) の高値・安値   |
//|  2. 06:00-12:00 UTC (15:00-21:00 JST) に、確定した5分足の終値が      |
//|     レンジを「最初に」抜けた方向を見る(1日1回だけ)                  |
//|  3. その方向が 60日モメンタム(前日終値 / 60日前の終値 - 1)の符号と  |
//|     一致すれば、次の足の始値(=新しい足ができた瞬間)に成行で入る     |
//|  4. 損切り: レンジの中央 / 利確: なし                               |
//|  5. 16:00 UTC (翌1:00 JST) に時間決済                              |
//|                                                                  |
//| 注意: 必ず5分足の履歴がある状態で使うこと。チャートの時間足は任意。 |
//|       サーバー時刻とUTCの差はブローカーごとに違うので必ず確認する。 |
//+------------------------------------------------------------------+
#property copyright "fx-gosan"
#property version   "1.00"
#property strict

//--- 資金管理
input double RiskPercent        = 0.5;   // 1回のリスク(残高に対する%)
//--- サーバー時刻 → UTC の換算
input int    ServerOffsetWinter = 2;     // 冬時間のサーバー時刻 = UTC + この時間
input int    ServerOffsetSummer = 3;     // 夏時間のサーバー時刻 = UTC + この時間
input bool   UseUSDST           = true;  // 米国の夏時間で冬/夏を切り替える(false なら常に冬の値)
//--- 時刻(UTC、時)
input int    RangeStartUTC      = 0;     // レンジ開始 (0 = 9:00 JST)
input int    RangeEndUTC        = 6;     // レンジ終了 (6 = 15:00 JST)
input int    EntryCutoffUTC     = 12;    // この時刻以降は新規エントリーしない (12 = 21:00 JST)
input int    ExitHourUTC        = 16;    // 時間決済 (16 = 翌1:00 JST)
//--- トレンドフィルター
input bool   UseTrendFilter     = true;  // 60日モメンタムと一致する方向だけ取る
input int    MomentumDays       = 60;    // モメンタムの日数
//--- 執行
input double MaxSpreadPrice     = 300.0; // これより広いスプレッド(価格単位、XAUJPYなら円)では入らない
input int    SlippagePoints     = 30;    // 許容スリッページ(ポイント)
input int    MagicNumber        = 20261218;

datetime g_lastBar = 0;

//+------------------------------------------------------------------+
//| n番目の日曜日の「日」を返す                                        |
//+------------------------------------------------------------------+
int NthSunday(int year, int month, int n)
{
   datetime first = StringToTime(StringFormat("%d.%02d.01", year, month));
   int dow = TimeDayOfWeek(first);          // 0 = 日曜
   int firstSunday = (dow == 0) ? 1 : (8 - dow);
   return firstSunday + 7 * (n - 1);
}

//--- 米国夏時間: 3月第2日曜 〜 11月第1日曜
bool IsUSDST(datetime t)
{
   int y = TimeYear(t);
   datetime s = StringToTime(StringFormat("%d.03.%02d", y, NthSunday(y, 3, 2)));
   datetime e = StringToTime(StringFormat("%d.11.%02d", y, NthSunday(y, 11, 1)));
   return (t >= s && t < e);
}

int ServerOffsetHours(datetime serverTime)
{
   if(!UseUSDST) return ServerOffsetWinter;
   return IsUSDST(serverTime) ? ServerOffsetSummer : ServerOffsetWinter;
}

datetime ToUTC(datetime serverTime)
{
   return serverTime - ServerOffsetHours(serverTime) * 3600;
}

datetime UTCDayStart(datetime utc)
{
   return utc - (utc % 86400);
}

//+------------------------------------------------------------------+
//| 今日(UTC)すでにこのEAで取引したか                                   |
//+------------------------------------------------------------------+
bool TradedToday(datetime dayStartUTC)
{
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderSymbol() != Symbol() || OrderMagicNumber() != MagicNumber) continue;
      if(ToUTC(OrderOpenTime()) >= dayStartUTC) return true;
   }
   for(int i = OrdersHistoryTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_HISTORY)) continue;
      if(OrderSymbol() != Symbol() || OrderMagicNumber() != MagicNumber) continue;
      if(ToUTC(OrderOpenTime()) >= dayStartUTC) return true;
   }
   return false;
}

//+------------------------------------------------------------------+
//| 時間決済: 決済時刻を過ぎた、または日付(UTC)が変わったポジションを閉じる |
//+------------------------------------------------------------------+
void ManageExit()
{
   datetime utc = ToUTC(TimeCurrent());
   datetime dayStart = UTCDayStart(utc);
   int hourUTC = TimeHour(utc);

   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderSymbol() != Symbol() || OrderMagicNumber() != MagicNumber) continue;
      if(OrderType() != OP_BUY && OrderType() != OP_SELL) continue;

      bool openedToday = (ToUTC(OrderOpenTime()) >= dayStart);
      if(hourUTC >= ExitHourUTC || !openedToday)
      {
         RefreshRates();
         double px = (OrderType() == OP_BUY) ? Bid : Ask;
         if(!OrderClose(OrderTicket(), OrderLots(), px, SlippagePoints, clrYellow))
            Print("時間決済に失敗: ", GetLastError());
      }
   }
}

//+------------------------------------------------------------------+
//| 東京レンジを計算。足りない場合は false                              |
//+------------------------------------------------------------------+
bool TokyoRange(datetime dayStartUTC, double &hi, double &lo)
{
   datetime rs = dayStartUTC + RangeStartUTC * 3600;
   datetime re = dayStartUTC + RangeEndUTC * 3600;
   hi = -DBL_MAX; lo = DBL_MAX;
   int count = 0;
   int bars = iBars(NULL, PERIOD_M5);
   for(int i = 1; i < bars && i < 600; i++)
   {
      datetime t = ToUTC(iTime(NULL, PERIOD_M5, i));
      if(t < rs) break;
      if(t >= re) continue;
      hi = MathMax(hi, iHigh(NULL, PERIOD_M5, i));
      lo = MathMin(lo, iLow(NULL, PERIOD_M5, i));
      count++;
   }
   int expected = (RangeEndUTC - RangeStartUTC) * 12;
   return (count >= expected * 0.8);   // 東京時間のデータが欠けている日は見送る(検証版と同じ)
}

//+------------------------------------------------------------------+
//| レンジ終了後で「最初に」終値がレンジを抜けた足の方向。                |
//| その足が直前の確定足(shift=1)なら方向を返し、それ以外は 0            |
//+------------------------------------------------------------------+
int FirstBreakJustNow(datetime dayStartUTC, double hi, double lo)
{
   datetime re = dayStartUTC + RangeEndUTC * 3600;
   // レンジ終了後の確定足を古い順に調べる
   int oldest = -1;
   for(int i = 1; i < 600; i++)
   {
      datetime t = ToUTC(iTime(NULL, PERIOD_M5, i));
      if(t < re) break;
      oldest = i;
   }
   if(oldest < 1) return 0;
   for(int i = oldest; i >= 1; i--)
   {
      double c = iClose(NULL, PERIOD_M5, i);
      int dir = 0;
      if(c > hi) dir = 1;
      else if(c < lo) dir = -1;
      if(dir != 0) return (i == 1) ? dir : 0;   // もっと前に抜けていたら今日は終わり
   }
   return 0;
}

//--- 60日モメンタムの符号(前日までの確定日足)
int TrendBias()
{
   double c1 = iClose(NULL, PERIOD_D1, 1);
   double cN = iClose(NULL, PERIOD_D1, 1 + MomentumDays);
   if(c1 <= 0 || cN <= 0) return 0;
   double m = c1 / cN - 1.0;
   if(m > 0) return 1;
   if(m < 0) return -1;
   return 0;
}

//--- リスク%から数量を計算
double CalcLots(double riskDist)
{
   double tickValue = MarketInfo(Symbol(), MODE_TICKVALUE);
   double tickSize  = MarketInfo(Symbol(), MODE_TICKSIZE);
   double step      = MarketInfo(Symbol(), MODE_LOTSTEP);
   double minLot    = MarketInfo(Symbol(), MODE_MINLOT);
   double maxLot    = MarketInfo(Symbol(), MODE_MAXLOT);
   if(tickValue <= 0 || tickSize <= 0 || step <= 0 || riskDist <= 0) return 0;

   double riskMoney = AccountBalance() * RiskPercent / 100.0;
   double lossPerLot = riskDist / tickSize * tickValue;
   double lots = MathFloor(riskMoney / lossPerLot / step) * step;
   if(lots < minLot) return 0;        // 最小ロットでもリスク超過なら入らない
   return MathMin(lots, maxLot);
}

//+------------------------------------------------------------------+
int OnInit()
{
   if(Period() > PERIOD_D1) Print("警告: チャートの時間足に関係なく5分足と日足を参照します");
   PrintFormat("TokyoBreakout 起動: サーバー時刻 %s / UTC換算 %s (オフセット +%d時間)",
               TimeToString(TimeCurrent()), TimeToString(ToUTC(TimeCurrent())), ServerOffsetHours(TimeCurrent()));
   return(INIT_SUCCEEDED);
}

void OnTick()
{
   ManageExit();

   datetime bt = iTime(NULL, PERIOD_M5, 0);
   if(bt == g_lastBar) return;      // 新しい5分足ができた最初のティックだけ判定
   g_lastBar = bt;

   datetime utc = ToUTC(TimeCurrent());
   datetime dayStart = UTCDayStart(utc);
   int hourUTC = TimeHour(utc);
   // 判定する確定足(shift=1)の時刻がエントリー時間帯にあること
   datetime lastClosedUTC = ToUTC(iTime(NULL, PERIOD_M5, 1));
   if(lastClosedUTC < dayStart + RangeEndUTC * 3600) return;
   if(TimeHour(lastClosedUTC) >= EntryCutoffUTC || hourUTC >= ExitHourUTC) return;
   if(UTCDayStart(lastClosedUTC) != dayStart) return;
   if(TradedToday(dayStart)) return;

   double hi, lo;
   if(!TokyoRange(dayStart, hi, lo)) return;

   int dir = FirstBreakJustNow(dayStart, hi, lo);
   if(dir == 0) return;

   if(UseTrendFilter)
   {
      int bias = TrendBias();
      if(bias != dir)
      {
         PrintFormat("ブレイク %s だがモメンタムと不一致のため見送り", dir > 0 ? "買い" : "売り");
         // 検証版と同じく、その日はもう取引しない(最初のブレイクだけを見る)。
         // FirstBreakJustNow が以降の足で 0 を返すので自然に見送りになる。
         return;
      }
   }

   RefreshRates();
   double spread = Ask - Bid;
   if(spread > MaxSpreadPrice) { PrintFormat("スプレッド %.1f が上限超えのため見送り", spread); return; }

   double price = (dir > 0) ? Ask : Bid;
   double sl = NormalizeDouble((hi + lo) / 2.0, Digits);
   double riskDist = MathAbs(price - sl);
   if(riskDist <= spread) { Print("損切り幅がスプレッド以下のため見送り"); return; }
   if((dir > 0 && sl >= price) || (dir < 0 && sl <= price)) return;

   double stopLevel = MarketInfo(Symbol(), MODE_STOPLEVEL) * Point;
   if(riskDist < stopLevel) { Print("損切り幅がブローカーの最小距離未満のため見送り"); return; }

   double lots = CalcLots(riskDist);
   if(lots <= 0) { Print("ロット計算不可(最小ロットでもリスク超過など)のため見送り"); return; }

   int ticket = OrderSend(Symbol(), dir > 0 ? OP_BUY : OP_SELL, lots, price, SlippagePoints, sl, 0,
                          "TokyoBO", MagicNumber, 0, dir > 0 ? clrDodgerBlue : clrTomato);
   if(ticket < 0)
      Print("発注失敗: ", GetLastError());
   else
      PrintFormat("エントリー %s %.2fロット 価格 %.1f 損切り %.1f (レンジ %.1f - %.1f)",
                  dir > 0 ? "買い" : "売り", lots, price, sl, lo, hi);
}
//+------------------------------------------------------------------+
