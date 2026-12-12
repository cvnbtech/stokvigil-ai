import 'dart:async';
import 'package:flutter/material.dart';
import '../config/theme.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../services/supabase_service.dart';
import '../services/fcm_service.dart';
import '../widgets/custom_widgets.dart';
import '../widgets/stock_detail_sheet.dart';
import '../widgets/orders_ledger_sheet.dart';

class DashboardScreen extends StatefulWidget {
  final VoidCallback onOpenCredentials;

  const DashboardScreen({super.key, required this.onOpenCredentials});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  bool _isLoading = true;
  bool _hasCredentials = false;
  bool _isPortfolioVisible = false;
  bool _isPaperMode = false;
  Map<String, dynamic>? _paperPortfolio;
  double _totalValue = 0.0;
  double _totalInvested = 0.0;
  double _totalPnl = 0.0;
  double _totalPnlPct = 0.0;
  double? _totalDayPnl;
  List<PortfolioHolding> _holdings = [];
  List<double> _sparkPoints = [];
  Map<String, dynamic>? _fiiDiiFlows;
  StreamSubscription<Map<String, dynamic>>? _tickSub;

  @override
  void initState() {
    super.initState();
    _loadPortfolioData();
    _tickSub = ApiService.liveTickStream.listen(_handleLiveTick);
  }

  @override
  void dispose() {
    _tickSub?.cancel();
    super.dispose();
  }

  void _handleLiveTick(Map<String, dynamic> tick) {
    if (!mounted || _holdings.isEmpty) return;
    final rawSym = (tick['symbol']?.toString() ?? '').trim().toUpperCase();
    final cleanSym = rawSym.replaceAll(RegExp(r'\.(BO|NS)$'), '');
    final newPrice = (tick['price'] as num? ?? 0.0).toDouble();
    if (cleanSym.isEmpty || newPrice <= 0) return;

    bool changed = false;
    double nextTotalValue = 0.0;
    double nextTotalInvested = 0.0;
    final nextHoldings = <PortfolioHolding>[];

    for (final h in _holdings) {
      final hClean = h.cleanSymbol;
      final invVal = h.avgPrice > 0 ? h.avgPrice * h.quantity : 0.0;

      if (hClean == cleanSym || h.symbol.trim().toUpperCase() == rawSym) {
        changed = true;
        final posVal = double.parse((newPrice * h.quantity).toStringAsFixed(2));
        final pnl = h.avgPrice > 0 ? double.parse((posVal - invVal).toStringAsFixed(2)) : h.pnl;
        final pnlPct = h.avgPrice > 0 ? double.parse((((newPrice - h.avgPrice) / h.avgPrice) * 100.0).toStringAsFixed(2)) : h.pnlPercent;
        nextTotalValue += posVal;
        nextTotalInvested += invVal;
        nextHoldings.add(PortfolioHolding(
          symbol: h.symbol,
          name: h.name,
          exchange: h.exchange,
          quantity: h.quantity,
          avgPrice: h.avgPrice,
          currentPrice: double.parse(newPrice.toStringAsFixed(2)),
          currentValue: posVal,
          pnl: pnl,
          pnlPercent: pnlPct,
          peRatio: h.peRatio,
          debtToEquity: h.debtToEquity,
        ));
      } else {
        nextTotalValue += h.currentPrice * h.quantity;
        nextTotalInvested += invVal;
        nextHoldings.add(h);
      }
    }

    if (!changed) return;

    final effectiveInvested = nextTotalInvested > 0 ? nextTotalInvested : _totalInvested;
    setState(() {
      _holdings = nextHoldings;
      _totalValue = double.parse(nextTotalValue.toStringAsFixed(2));
      if (effectiveInvested > 0) {
        _totalPnl = double.parse((_totalValue - effectiveInvested).toStringAsFixed(2));
        _totalPnlPct = double.parse(((_totalPnl / effectiveInvested) * 100.0).toStringAsFixed(2));
      }
    });
  }

  Future<void> _loadPortfolioData() async {
    final user = SupabaseService().currentUser;
    if (user == null) {
      setState(() {
        _isLoading = false;
        _hasCredentials = false;
        _holdings = [];
      });
      return;
    }

    // Auto-sync FCM device token in background
    FcmService().syncDeviceToken(user.id);

    // Fetch FII/DII net flows in background
    ApiService().fetchFiiDiiFlows().then((flows) {
      if (mounted && flows != null) {
        setState(() => _fiiDiiFlows = flows);
      }
    });

    setState(() => _isLoading = true);
    Map<String, dynamic> data = {};
    Map<String, dynamic>? paperData;
    final boot = await ApiService().fetchBootstrap(user.id);
    if (boot != null && boot['status'] == 'success') {
      data = Map<String, dynamic>.from((boot['portfolio'] as Map?) ?? {});
      paperData = boot['paper_portfolio'] is Map
          ? Map<String, dynamic>.from(boot['paper_portfolio'] as Map)
          : null;
    } else {
      final results = await Future.wait([
        ApiService().fetchPortfolioSummary(user.id),
        ApiService().fetchPaperPortfolio(user.id),
      ]);
      data = results[0] ?? {};
      paperData = results[1];
    }
    
    if (mounted) {
      final todayStr = DateTime.now().toIso8601String().split('T')[0];
      final tokenDate = data['token_date']?.toString();
      final isTokenValidToday = (data['has_credentials'] == true) && (tokenDate == todayStr);

      setState(() {
        _hasCredentials = isTokenValidToday;
        _paperPortfolio = paperData;
        _totalValue = (data['total_portfolio_value'] ?? 0.0).toDouble();
        _totalInvested = (data['total_investment_value'] ?? 0.0).toDouble();
        _totalPnl = (data['total_pnl'] ?? 0.0).toDouble();
        _totalPnlPct = (data['total_pnl_percent'] ?? 0.0).toDouble();
        _totalDayPnl = data['total_day_pnl'] != null ? (data['total_day_pnl'] as num).toDouble() : null;
        
        final list = (data['holdings'] as List? ?? []);
        _holdings = list.map((item) => PortfolioHolding.fromJson(item)).toList();
        _isLoading = false;
      });

      // Fetch real intraday 5m closes for primary holding sparkline
      if (_holdings.isNotEmpty) {
        final primarySym = _holdings.first.symbol;
        ApiService().fetchStockCandles(symbol: primarySym, interval: '5m', period: '1d').then((candlePayload) {
          if (!mounted || candlePayload == null) return;
          final rawCandles = (candlePayload['candles'] as List?) ?? [];
          final closes = rawCandles
              .map((c) => (c is Map && c['close'] is num) ? (c['close'] as num).toDouble() : null)
              .whereType<double>()
              .toList();
          if (closes.length >= 2) {
            setState(() => _sparkPoints = closes.length > 36 ? closes.sublist(closes.length - 36) : closes);
          }
        });
      }
    }
  }

  String _getGreeting() {
    final hour = DateTime.now().hour;
    if (hour < 12) {
      return "Good morning 👋";
    } else if (hour < 17) {
      return "Good afternoon 👋";
    } else {
      return "Good evening 👋";
    }
  }

  String _getUserName() {
    final user = SupabaseService().currentUser;
    if (user == null) return "Investor";
    final metaName = user.userMetadata?['full_name'] ?? user.userMetadata?['name'];
    if (metaName != null && metaName.toString().trim().isNotEmpty) {
      return metaName.toString().trim();
    }
    if (user.email != null && user.email!.isNotEmpty) {
      final handle = user.email!.split('@').first;
      if (handle.isNotEmpty) {
        return handle[0].toUpperCase() + handle.substring(1);
      }
    }
    return "Investor";
  }

  String _formatCurrency(double value) {
    final intPart = value.truncate().abs();
    final str = intPart.toString();
    if (str.length <= 3) return str;
    
    final last3 = str.substring(str.length - 3);
    final rest = str.substring(0, str.length - 3);
    
    final formattedRest = rest.replaceAllMapped(
      RegExp(r'(\d)(?=(\d{2})+(?!\d))'),
      (Match m) => '${m[1]},',
    );
    
    return '$formattedRest,$last3';
  }

  String _getDecimals(double value) {
    final frac = ((value.abs() - value.abs().truncate()) * 100).round();
    return frac.toString().padLeft(2, '0');
  }

  @override
  Widget build(BuildContext context) {
    final paperCash = (_paperPortfolio?['paper_cash_balance'] as num? ?? 200000.0).toDouble();
    final paperEquity = (_paperPortfolio?['total_portfolio_value'] as num? ?? paperCash).toDouble();
    final paperPnl = (_paperPortfolio?['total_pnl'] as num? ?? 0.0).toDouble();
    final paperPnlPct = (_paperPortfolio?['total_pnl_percent'] as num? ?? (paperEquity > 0 ? (paperPnl / 200000.0) * 100.0 : 0.0)).toDouble();
    final paperHoldingsRaw = (_paperPortfolio?['holdings'] as List? ?? []);
    final paperHoldings = paperHoldingsRaw
        .map((p) => PortfolioHolding.fromJson({
              'symbol': p['symbol'],
              'name': p['symbol'],
              'exchange': p['exchange'] ?? 'NSE',
              'quantity': p['quantity'] ?? 0,
              'avg_price': p['avg_price'] ?? 0,
              'current_price': p['current_price'] ?? p['avg_price'] ?? 0,
              'current_value': p['current_value'] ?? ((p['quantity'] ?? 0) * (p['current_price'] ?? p['avg_price'] ?? 0)),
              'pnl': p['pnl'] ?? 0,
              'pnl_percent': p['pnl_percent'] ?? 0,
            }))
        .toList();

    final displayValue = _isPaperMode ? paperEquity : _totalValue;
    final displayPnl = _isPaperMode ? paperPnl : _totalPnl;
    final displayPnlPct = _isPaperMode ? paperPnlPct : _totalPnlPct;
    final displayHoldings = _isPaperMode ? paperHoldings : _holdings;
    final isPositive = displayPnl >= 0;

    return Scaffold(
      backgroundColor: Colors.transparent,
      body: SafeArea(
        bottom: false,
        child: RefreshIndicator(
          onRefresh: _loadPortfolioData,
          color: AppTheme.cyan,
          backgroundColor: AppTheme.cardBackground,
          child: CustomScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            slivers: [
              SliverPadding(
                padding: const EdgeInsets.fromLTRB(20.0, 14.0, 20.0, 0),
                sliver: SliverToBoxAdapter(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
              // Top Brand Header with Key Active Badge
              StokVigilBrandHeader(
                logoSize: 38,
                trailing: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    GestureDetector(
                      onTap: () => OrdersLedgerSheet.show(context),
                      child: Container(
                        margin: const EdgeInsets.only(right: 6),
                        padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 6),
                        decoration: BoxDecoration(
                          color: AppTheme.gold.withOpacity(0.14),
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(color: AppTheme.gold.withOpacity(0.42)),
                        ),
                        child: const Text(
                          "Orders",
                          style: TextStyle(color: AppTheme.gold, fontWeight: FontWeight.w900, fontSize: 11),
                        ),
                      ),
                    ),
                    GestureDetector(
                      onTap: widget.onOpenCredentials,
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                        decoration: BoxDecoration(
                          color: (_hasCredentials ? AppTheme.primaryEmerald : AppTheme.primaryAmber).withOpacity(0.14),
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(
                            color: _hasCredentials ? AppTheme.primaryEmerald : AppTheme.primaryAmber,
                            width: 1.2,
                          ),
                          boxShadow: [
                            BoxShadow(
                              color: (_hasCredentials ? AppTheme.primaryEmerald : AppTheme.primaryAmber).withOpacity(0.18),
                              blurRadius: 8,
                              offset: const Offset(0, 2),
                            ),
                          ],
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              "●",
                              style: TextStyle(
                                fontSize: 10,
                                color: _hasCredentials ? AppTheme.primaryEmerald : AppTheme.primaryAmber,
                              ),
                            ),
                            const SizedBox(width: 6),
                            Text(
                              _hasCredentials ? "Demat Linked" : "Connect Demat",
                              style: TextStyle(
                                color: _hasCredentials ? AppTheme.primaryEmerald : AppTheme.gold,
                                fontWeight: FontWeight.w900,
                                fontSize: 11.5,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),

              // Live Demat vs Paper Sandbox Switcher (Translucent Glass Pill)
              Container(
                padding: const EdgeInsets.all(3),
                decoration: BoxDecoration(
                  color: const Color(0x16FFF8EE),
                  borderRadius: BorderRadius.circular(999),
                  border: Border.all(color: AppTheme.cardBorder),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: GestureDetector(
                        onTap: () => setState(() => _isPaperMode = false),
                        child: Container(
                          padding: const EdgeInsets.symmetric(vertical: 7),
                          decoration: BoxDecoration(
                            color: !_isPaperMode ? AppTheme.primaryAmber.withOpacity(0.24) : Colors.transparent,
                            borderRadius: BorderRadius.circular(999),
                          ),
                          alignment: Alignment.center,
                          child: Text(
                            "Live Demat",
                            style: TextStyle(
                              color: !_isPaperMode ? AppTheme.gold : AppTheme.textSecondary,
                              fontWeight: FontWeight.w900,
                              fontSize: 11.5,
                            ),
                          ),
                        ),
                      ),
                    ),
                    Expanded(
                      child: GestureDetector(
                        onTap: () => setState(() => _isPaperMode = true),
                        child: Container(
                          padding: const EdgeInsets.symmetric(vertical: 7),
                          decoration: BoxDecoration(
                            color: _isPaperMode ? AppTheme.gold.withOpacity(0.22) : Colors.transparent,
                            borderRadius: BorderRadius.circular(999),
                          ),
                          alignment: Alignment.center,
                          child: Text(
                            "₹2L Practice",
                            style: TextStyle(
                              color: _isPaperMode ? AppTheme.gold : AppTheme.textSecondary,
                              fontWeight: FontWeight.w900,
                              fontSize: 11.5,
                            ),
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),

              // Compact Frosted Status Ribbon: User + Institutional Flow
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          "${_getGreeting().replaceAll('👋', '').trim()}, ${_getUserName()}",
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            color: AppTheme.textPrimary,
                            fontSize: 15,
                            fontWeight: FontWeight.w800,
                            letterSpacing: -0.2,
                          ),
                        ),
                        if (_fiiDiiFlows != null)
                          Text(
                            "Institutions ${(_fiiDiiFlows!['combined_net'] ?? 0) >= 0 ? '+' : ''}₹${((_fiiDiiFlows!['combined_net'] ?? 0) as num).toStringAsFixed(0)} Cr",
                            style: TextStyle(
                              color: (_fiiDiiFlows!['combined_net'] ?? 0) >= 0 ? AppTheme.primaryEmerald : AppTheme.dangerRose,
                              fontSize: 11,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 14),

              // Stacked Luminous Hero STOKVIGIL VAULT Card (Matches Reference Lip)
              Stack(
                clipBehavior: Clip.none,
                children: [
                  Positioned(
                    left: 16,
                    right: 16,
                    bottom: -8,
                    child: Container(
                      height: 24,
                      decoration: BoxDecoration(
                        color: const Color(0x22FFF8EE),
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(color: AppTheme.cardBorder),
                      ),
                    ),
                  ),
                  Container(
                    padding: const EdgeInsets.all(20),
                    decoration: BoxDecoration(
                      gradient: AppTheme.heroVaultGradient,
                      borderRadius: BorderRadius.circular(24),
                      border: Border.all(color: Colors.white.withOpacity(0.45), width: 1.2),
                      boxShadow: [
                        BoxShadow(
                          color: AppTheme.primaryAmber.withOpacity(0.42),
                          blurRadius: 30,
                          offset: const Offset(0, 12),
                        ),
                      ],
                    ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    // Header Label with Eye Visibility Toggle Icon
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          _isPaperMode ? "PRACTICE VAULT (₹2L)" : "STOKVIGIL VAULT",
                          style: const TextStyle(
                            color: Color(0xE6FFFFFF),
                            fontSize: 11,
                            fontWeight: FontWeight.w900,
                            letterSpacing: 0.9,
                          ),
                        ),
                        GestureDetector(
                          onTap: () => setState(() => _isPortfolioVisible = !_isPortfolioVisible),
                          behavior: HitTestBehavior.opaque,
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                            decoration: BoxDecoration(
                              color: const Color(0x470E0D0C),
                              borderRadius: BorderRadius.circular(999),
                              border: Border.all(
                                color: Colors.white.withOpacity(0.28),
                                width: 0.9,
                              ),
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(
                                  _isPortfolioVisible ? Icons.visibility_outlined : Icons.visibility_off_outlined,
                                  color: Colors.white,
                                  size: 14,
                                ),
                                const SizedBox(width: 4),
                                Text(
                                  _isPortfolioVisible ? "Hide" : "Show",
                                  style: const TextStyle(
                                    color: Colors.white,
                                    fontSize: 10.5,
                                    fontWeight: FontWeight.w800,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),

                    // Main Portfolio Value (Masked / Unmasked)
                    if (_isPortfolioVisible)
                      FittedBox(
                        fit: BoxFit.scaleDown,
                        alignment: Alignment.centerLeft,
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.baseline,
                          textBaseline: TextBaseline.alphabetic,
                          children: [
                            Text(
                              "₹${_formatCurrency(displayValue)}",
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 34,
                                fontWeight: FontWeight.w900,
                                letterSpacing: -0.6,
                                fontFeatures: [FontFeature.tabularFigures()],
                              ),
                            ),
                            Text(
                              ".${_getDecimals(displayValue)}",
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 22,
                                fontWeight: FontWeight.w900,
                                fontFeatures: [FontFeature.tabularFigures()],
                              ),
                            ),
                          ],
                        ),
                      )
                    else
                      const Text(
                        "₹ • • • • • •",
                        style: TextStyle(
                          color: Colors.white,
                          fontSize: 32,
                          fontWeight: FontWeight.w900,
                          letterSpacing: 2.0,
                        ),
                      ),
                    const SizedBox(height: 10),

                    // Returns, Percentage Badge, All Time
                    Wrap(
                      crossAxisAlignment: WrapCrossAlignment.center,
                      spacing: 8,
                      runSpacing: 6,
                      children: [
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                          decoration: BoxDecoration(
                            color: const Color(0x590E0D0C),
                            borderRadius: BorderRadius.circular(999),
                            border: Border.all(
                              color: Colors.white.withOpacity(0.22),
                              width: 1,
                            ),
                          ),
                          child: Text(
                            _isPortfolioVisible
                                ? "${isPositive ? '↑ +' : '↓ -'}₹${_formatCurrency(displayPnl.abs())}"
                                : "••••••",
                            style: TextStyle(
                              color: isPositive ? AppTheme.primaryEmerald : AppTheme.dangerRose,
                              fontWeight: FontWeight.w900,
                              fontSize: 13,
                            ),
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                          decoration: BoxDecoration(
                            color: const Color(0x470E0D0C),
                            borderRadius: BorderRadius.circular(999),
                            border: Border.all(
                              color: Colors.white.withOpacity(0.28),
                              width: 1,
                            ),
                          ),
                          child: Text(
                            _isPortfolioVisible
                                ? "${isPositive ? '+' : '-'}${displayPnlPct.abs().toStringAsFixed(2)}%"
                                : "••• %",
                            style: const TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.w900,
                              fontSize: 11,
                            ),
                          ),
                        ),
                        Text(
                          _isPaperMode ? "Practice Capital ₹2L" : "All Time",
                          style: const TextStyle(
                            color: Color(0xD9FFFFFF),
                            fontSize: 11.5,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),

                    // Glowing Sparkline Area Chart
                    SizedBox(
                      height: 44,
                      width: double.infinity,
                      child: CustomPaint(
                        painter: PortfolioSparklinePainter(
                          isPositive: isPositive,
                          points: _sparkPoints,
                        ),
                      ),
                    ),
                    const SizedBox(height: 12),

                    // Divider
                    Divider(color: Colors.white.withOpacity(0.24), height: 1),
                    const SizedBox(height: 12),

                    // 3-Column Stats Footer: Invested | Holdings | Day P&L
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        // Column 1: Invested or Cash
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                _isPaperMode ? "Paper Cash" : "Invested",
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(color: Color(0xD9FFFFFF), fontSize: 10.5, fontWeight: FontWeight.w600),
                              ),
                              const SizedBox(height: 3),
                              Text(
                                _isPortfolioVisible
                                    ? "₹${_formatCurrency(_isPaperMode ? paperCash : (displayValue - displayPnl).clamp(0.0, double.infinity))}"
                                    : "₹ ••••••",
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 14,
                                  fontWeight: FontWeight.w900,
                                  fontFeatures: [FontFeature.tabularFigures()],
                                ),
                              ),
                            ],
                          ),
                        ),
                        // Column 2: Holdings
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text(
                                "Holdings",
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(color: Color(0xD9FFFFFF), fontSize: 10.5, fontWeight: FontWeight.w600),
                              ),
                              const SizedBox(height: 3),
                              Text(
                                _isPortfolioVisible
                                    ? "${displayHoldings.length} Stocks"
                                    : "•• Stocks",
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 14,
                                  fontWeight: FontWeight.w900,
                                  fontFeatures: [FontFeature.tabularFigures()],
                                ),
                              ),
                            ],
                          ),
                        ),
                        // Column 3: Day P&L
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text(
                                "Day P&L",
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(color: Color(0xD9FFFFFF), fontSize: 10.5, fontWeight: FontWeight.w600),
                              ),
                              const SizedBox(height: 3),
                              Text(
                                !_isPortfolioVisible
                                    ? "••••••"
                                    : _totalDayPnl != null
                                        ? "${_totalDayPnl! >= 0 ? '+₹' : '-₹'}${_formatCurrency(_totalDayPnl!.abs())}"
                                        : "--",
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 14,
                                  fontWeight: FontWeight.w900,
                                  fontFeatures: [FontFeature.tabularFigures()],
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
                  ),
                ],
              ),
              const SizedBox(height: 22),

              // 4 Circular Liquid Glass Quick-Action Orbs (Buy / Sell / SL-L / Paper)
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceAround,
                children: [
                  CircularOrbButton(
                    label: "Buy",
                    icon: Icons.add_rounded,
                    accentColor: AppTheme.primaryEmerald,
                    onTap: () {
                      if (displayHoldings.isNotEmpty) {
                        final h = displayHoldings.first;
                        TradeOrderModal.show(
                          context,
                          symbol: h.symbol,
                          currentPrice: h.currentPrice,
                          initialType: 'BUY',
                          initialOrderType: 'LIMIT',
                          initialIsPaper: _isPaperMode,
                          exchange: h.exch,
                        );
                      } else {
                        OrdersLedgerSheet.show(context);
                      }
                    },
                  ),
                  CircularOrbButton(
                    label: "Sell",
                    icon: Icons.remove_rounded,
                    accentColor: AppTheme.dangerRose,
                    onTap: () {
                      if (displayHoldings.isNotEmpty) {
                        final h = displayHoldings.first;
                        TradeOrderModal.show(
                          context,
                          symbol: h.symbol,
                          currentPrice: h.currentPrice,
                          initialType: 'SELL',
                          initialOrderType: 'LIMIT',
                          initialIsPaper: _isPaperMode,
                          exchange: h.exch,
                        );
                      } else {
                        OrdersLedgerSheet.show(context);
                      }
                    },
                  ),
                  CircularOrbButton(
                    label: "Stop-Loss",
                    icon: Icons.shield_outlined,
                    accentColor: AppTheme.gold,
                    onTap: () {
                      if (displayHoldings.isNotEmpty) {
                        final h = displayHoldings.first;
                        TradeOrderModal.show(
                          context,
                          symbol: h.symbol,
                          currentPrice: h.currentPrice,
                          initialType: 'BUY',
                          initialOrderType: 'SL-L',
                          initialIsPaper: _isPaperMode,
                          exchange: h.exch,
                        );
                      } else {
                        OrdersLedgerSheet.show(context);
                      }
                    },
                  ),
                  CircularOrbButton(
                    label: "Paper",
                    icon: Icons.science_outlined,
                    active: _isPaperMode,
                    onTap: () => setState(() => _isPaperMode = !_isPaperMode),
                  ),
                ],
              ),
              const SizedBox(height: 18),

              // Active Holdings Section Header (Matches Screenshot)
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Flexible(
                    child: Text(
                      _isPaperMode ? "Practice Positions" : "Active Holdings",
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w900),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Text(
                    "Tap for details • ${displayHoldings.length} stocks",
                    style: const TextStyle(color: AppTheme.cyan, fontSize: 12, fontWeight: FontWeight.bold),
                  ),
                ],
              ),
              const SizedBox(height: 10),
                    ],
                  ),
                ),
              ),
              if (_isLoading)
                const SliverFillRemaining(
                  hasScrollBody: false,
                  child: Center(
                    child: Padding(
                      padding: EdgeInsets.all(30),
                      child: CircularProgressIndicator(color: AppTheme.cyan),
                    ),
                  ),
                )
              else if (displayHoldings.isEmpty)
                SliverPadding(
                  padding: EdgeInsets.fromLTRB(20, 0, 20, 90 + MediaQuery.paddingOf(context).bottom),
                  sliver: SliverToBoxAdapter(
                    child: GlassCard(
                                  child: Column(
                                    children: [
                                      const Icon(Icons.account_balance_wallet_outlined, color: AppTheme.textSecondary, size: 36),
                                      const SizedBox(height: 10),
                                      Text(
                                        _isPaperMode ? "No Open Paper Positions" : "No Holdings Found or Token Expired",
                                        style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold),
                                      ),
                                      const SizedBox(height: 5),
                                      Text(
                                        _isPaperMode
                                            ? "Place a simulated Paper Sandbox order on any stock to track MTM here."
                                            : "Tap 'Connect Demat' to setup your broker session token.",
                                        textAlign: TextAlign.center,
                                        style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12),
                                      ),
                                      if (!_isPaperMode) ...[
                                        const SizedBox(height: 14),
                                          Container(
                                            height: 44,
                                            decoration: BoxDecoration(
                                              gradient: AppTheme.heroVaultGradient,
                                              borderRadius: BorderRadius.circular(999),
                                              border: Border.all(color: Colors.white.withOpacity(0.35), width: 1),
                                              boxShadow: [
                                                BoxShadow(
                                                  color: AppTheme.primaryAmber.withOpacity(0.38),
                                                  blurRadius: 14,
                                                  offset: const Offset(0, 4),
                                                ),
                                              ],
                                            ),
                                          child: ElevatedButton.icon(
                                            style: ElevatedButton.styleFrom(
                                              backgroundColor: Colors.transparent,
                                              shadowColor: Colors.transparent,
                                              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(999)),
                                              padding: const EdgeInsets.symmetric(horizontal: 20),
                                            ),
                                            onPressed: widget.onOpenCredentials,
                                            icon: const Icon(Icons.bolt_rounded, color: Colors.white, size: 17),
                                            label: const Text(
                                              "Connect Demat Broker →",
                                              style: TextStyle(
                                                color: Colors.white,
                                                fontWeight: FontWeight.w900,
                                                fontSize: 13.5,
                                                shadows: [Shadow(color: Color(0x55000000), blurRadius: 4)],
                                              ),
                                            ),
                                          ),
                                        ),
                                        const SizedBox(height: 10),
                                        TextButton.icon(
                                          onPressed: () => setState(() => _isPaperMode = true),
                                          icon: const Icon(Icons.science_outlined, color: AppTheme.gold, size: 16),
                                          label: const Text(
                                            "Try ₹2L Practice Mode",
                                            style: TextStyle(
                                              color: AppTheme.gold,
                                              fontWeight: FontWeight.w800,
                                              fontSize: 12.5,
                                            ),
                                          ),
                                        ),
                                      ],
                                    ],
                                  ),
                                ),
                  ),
                )
              else
                SliverPadding(
                  padding: EdgeInsets.fromLTRB(20, 0, 20, 90 + MediaQuery.paddingOf(context).bottom),
                  sliver: SliverList.builder(
                    itemCount: displayHoldings.length,
                    itemBuilder: (context, index) {
                      final item = displayHoldings[index];
                      final pnlPos = item.pnl >= 0;
                    return GlassCard(
                      margin: const EdgeInsets.only(bottom: 12),
                      onTap: () => StockDetailBottomSheet.show(context, holding: item),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            crossAxisAlignment: CrossAxisAlignment.center,
                            children: [
                              Expanded(
                                child: Row(
                                  children: [
                                    Container(
                                      width: 38,
                                      height: 38,
                                      decoration: BoxDecoration(
                                        color: pnlPos ? AppTheme.primaryEmerald.withOpacity(0.12) : AppTheme.dangerRose.withOpacity(0.12),
                                        borderRadius: BorderRadius.circular(10),
                                        border: Border.all(
                                          color: pnlPos ? AppTheme.primaryEmerald.withOpacity(0.3) : AppTheme.dangerRose.withOpacity(0.3),
                                        ),
                                      ),
                                      child: Center(
                                        child: Text(
                                          item.cleanSymbol.substring(0, item.cleanSymbol.length > 2 ? 2 : item.cleanSymbol.length),
                                          style: TextStyle(
                                            color: pnlPos ? AppTheme.primaryEmerald : AppTheme.dangerRose,
                                            fontWeight: FontWeight.w900,
                                            fontSize: 12,
                                          ),
                                        ),
                                      ),
                                    ),
                                    const SizedBox(width: 10),
                                    Flexible(
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Row(
                                            children: [
                                              Flexible(
                                                child: Text(
                                                  item.displayName,
                                                  overflow: TextOverflow.ellipsis,
                                                  style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w900, fontSize: 14),
                                                ),
                                              ),
                                              const SizedBox(width: 5),
                                              Container(
                                                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 1),
                                                decoration: BoxDecoration(
                                                  color: item.exch == 'BSE' ? Colors.amber.withOpacity(0.15) : AppTheme.cyan.withOpacity(0.15),
                                                  borderRadius: BorderRadius.circular(4),
                                                  border: Border.all(
                                                    color: item.exch == 'BSE' ? Colors.amber.withOpacity(0.4) : AppTheme.cyan.withOpacity(0.4),
                                                  ),
                                                ),
                                                child: Text(
                                                  item.exch,
                                                  style: TextStyle(
                                                    color: item.exch == 'BSE' ? Colors.amber : AppTheme.cyan,
                                                    fontSize: 9,
                                                    fontWeight: FontWeight.w800,
                                                  ),
                                                ),
                                              ),
                                            ],
                                          ),
                                          const SizedBox(height: 2),
                                          Text(
                                            "${item.cleanSymbol} • Qty: ${item.quantity.toInt()} • Avg: ₹${item.avgPrice}",
                                            overflow: TextOverflow.ellipsis,
                                            style: const TextStyle(color: AppTheme.textSecondary, fontSize: 11),
                                          ),
                                        ],
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              const SizedBox(width: 8),
                              Column(
                                crossAxisAlignment: CrossAxisAlignment.end,
                                children: [
                                  Text(
                                    item.currentPrice > 0 ? "₹${item.currentPrice.toStringAsFixed(2)}" : "--",
                                    style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w900, fontSize: 14),
                                  ),
                                  const SizedBox(height: 2),
                                  Text(
                                    item.currentPrice > 0
                                        ? "${pnlPos ? '+' : ''}₹${item.pnl.toStringAsFixed(1)} (${pnlPos ? '+' : ''}${item.pnlPct.toStringAsFixed(1)}%)"
                                        : "--",
                                    style: TextStyle(
                                      color: pnlPos ? AppTheme.primaryEmerald : AppTheme.dangerRose,
                                      fontSize: 11,
                                      fontWeight: FontWeight.w800,
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                          const SizedBox(height: 10),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Flexible(
                                child: Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                                  decoration: BoxDecoration(
                                    color: AppTheme.cyan.withOpacity(0.08),
                                    borderRadius: BorderRadius.circular(6),
                                    border: Border.all(color: AppTheme.cyan.withOpacity(0.25)),
                                  ),
                                  child: Text(
                                    "P/E: ${item.peRatio != null ? item.peRatio!.toStringAsFixed(1) : '--'} • Debt/Eq: ${item.debtToEquity != null ? item.debtToEquity!.toStringAsFixed(2) : '--'}",
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(color: AppTheme.cyan, fontSize: 10, fontWeight: FontWeight.bold),
                                  ),
                                ),
                              ),
                              const SizedBox(width: 8),
                              Row(
                                children: const [
                                  Text("1-Tap Order ", style: TextStyle(color: AppTheme.textSecondary, fontSize: 11, fontWeight: FontWeight.w600)),
                                  Icon(Icons.arrow_forward_ios, color: AppTheme.cyan, size: 10),
                                ],
                              ),
                            ],
                          ),
                        ],
                      ),
                      );
                    },
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────
// GLOWING PORTFOLIO SPARKLINE AREA CHART
// ─────────────────────────────────────────────
class PortfolioSparklinePainter extends CustomPainter {
  final bool isPositive;
  final List<double> points;

  const PortfolioSparklinePainter({this.isPositive = true, this.points = const []});

  @override
  void paint(Canvas canvas, Size size) {
    final color = isPositive ? Colors.white : const Color(0xFFFFE4E6);
    final path = Path();

    if (points.length >= 2) {
      double minV = points.first;
      double maxV = points.first;
      for (final p in points) {
        if (p < minV) minV = p;
        if (p > maxV) maxV = p;
      }
      final span = (maxV - minV).abs() < 0.001 ? 1.0 : (maxV - minV);
      for (int i = 0; i < points.length; i++) {
        final x = (i / (points.length - 1)) * size.width;
        final y = size.height * 0.88 - ((points[i] - minV) / span) * (size.height * 0.74);
        if (i == 0) {
          path.moveTo(x, y);
        } else {
          path.lineTo(x, y);
        }
      }
    } else {
      // Flat neutral baseline when intraday ticks are awaiting stream (never fabricate fake price trends)
      final flatY = size.height * 0.5;
      path.moveTo(0, flatY);
      path.lineTo(size.width, flatY);
    }

    // Gradient fill below curve
    final fillPath = Path.from(path)
      ..lineTo(size.width, size.height)
      ..lineTo(0, size.height)
      ..close();

    final fillPaint = Paint()
      ..shader = LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [
          color.withOpacity(0.24),
          color.withOpacity(0.0),
        ],
      ).createShader(Rect.fromLTWH(0, 0, size.width, size.height));

    canvas.drawPath(fillPath, fillPaint);

    // Subtle glow filter
    final glowPaint = Paint()
      ..color = color.withOpacity(0.35)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 4.0
      ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 3);
    canvas.drawPath(path, glowPaint);

    // Crisp stroke line
    final linePaint = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.2
      ..strokeCap = StrokeCap.round;
    canvas.drawPath(path, linePaint);
  }

  @override
  bool shouldRepaint(covariant PortfolioSparklinePainter oldDelegate) =>
      oldDelegate.isPositive != isPositive || oldDelegate.points != points;
}
