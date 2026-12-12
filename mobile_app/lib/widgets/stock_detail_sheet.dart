import 'dart:ui';
import 'package:flutter/material.dart';
import '../config/theme.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../screens/backtest_screen.dart';
import '../widgets/custom_widgets.dart';

class StockDetailBottomSheet extends StatefulWidget {
  final PortfolioHolding holding;

  const StockDetailBottomSheet({super.key, required this.holding});

  static Future<void> show(BuildContext context, {required PortfolioHolding holding}) {
    return showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => StockDetailBottomSheet(holding: holding),
    );
  }

  @override
  State<StockDetailBottomSheet> createState() => _StockDetailBottomSheetState();
}

class _StockDetailBottomSheetState extends State<StockDetailBottomSheet> {
  Map<String, dynamic>? _analysis;
  Map<String, dynamic>? _depth;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final results = await Future.wait([
      ApiService().fetchStockAnalysis(widget.holding.cleanSymbol),
      ApiService().fetchStockDepth(widget.holding.cleanSymbol, exchange: widget.holding.exch),
    ]);
    if (!mounted) return;
    setState(() {
      _analysis = results[0];
      _depth = results[1];
      _loading = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    final h = widget.holding;
    final pnlPos = h.pnl >= 0;
    final cam = (_analysis?['camarilla_levels'] as Map?) ?? {};
    final mtf = _analysis?['mtf_confluence']?.toString() ?? '--';
    final vsa = _analysis?['vsa_signal']?.toString() ?? '--';
    final oi = _analysis?['oi_buildup']?.toString() ?? '--';
    final var95 = _analysis?['var_95_1d_pct'] != null ? '${_analysis!['var_95_1d_pct']}%' : '--';
    final score = _analysis?['confluence_score']?.toString() ?? '--';
    final targetStr = _analysis?['target']?.toString() ?? '--';
    final slStr = _analysis?['stop_loss']?.toString() ?? '--';

    return DraggableScrollableSheet(
      initialChildSize: 0.72,
      minChildSize: 0.48,
      maxChildSize: 0.92,
      builder: (context, scrollController) => ClipRRect(
        borderRadius: const BorderRadius.vertical(top: Radius.circular(28)),
        child: BackdropFilter(
          filter: ImageFilter.blur(sigmaX: 28, sigmaY: 28),
          child: Container(
            padding: EdgeInsets.fromLTRB(20, 14, 20, 18 + MediaQuery.paddingOf(context).bottom),
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [
                  Color(0x28FFF8EE),
                  Color(0x16FFF8EE),
                  Color(0x52181411),
                ],
                stops: [0.0, 0.35, 1.0],
              ),
              borderRadius: const BorderRadius.vertical(top: Radius.circular(28)),
              border: const Border(
                top: BorderSide(color: AppTheme.rimSpecular, width: 1.4),
                left: BorderSide(color: AppTheme.cardBorder, width: 1),
                right: BorderSide(color: AppTheme.cardBorder, width: 1),
              ),
            ),
            child: ListView(
          controller: scrollController,
          children: [
            Center(
              child: Container(
                width: 42,
                height: 4,
                decoration: BoxDecoration(
                  color: AppTheme.textMuted,
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
            ),
            const SizedBox(height: 16),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Text(
                            h.cleanSymbol,
                            style: const TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w900),
                          ),
                          const SizedBox(width: 8),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                            decoration: BoxDecoration(
                              color: AppTheme.cyan.withOpacity(0.15),
                              borderRadius: BorderRadius.circular(6),
                              border: Border.all(color: AppTheme.borderCyan),
                            ),
                            child: Text(
                              h.exch,
                              style: const TextStyle(color: AppTheme.cyan, fontSize: 10, fontWeight: FontWeight.w800),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 3),
                      Text(
                        h.displayName,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12),
                      ),
                    ],
                  ),
                ),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Text(
                      "₹${h.currentPrice.toStringAsFixed(2)}",
                      style: const TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w900),
                    ),
                    Text(
                      "${pnlPos ? '+' : ''}${h.pnlPercent.toStringAsFixed(2)}% (Qty ${h.quantity})",
                      style: TextStyle(
                        color: pnlPos ? AppTheme.primaryEmerald : AppTheme.dangerRose,
                        fontSize: 11.5,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ],
                ),
              ],
            ),
            const SizedBox(height: 16),

            if (_loading)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 28),
                child: Center(child: CircularProgressIndicator(color: AppTheme.cyan)),
              )
            else ...[
              // Confluence & Quant Telemetry
              Row(
                children: [
                  _metricTile("CONFLUENCE", "$score%", AppTheme.cyan),
                  const SizedBox(width: 8),
                  _metricTile("MTF TREND", mtf, AppTheme.primaryEmerald),
                  const SizedBox(width: 8),
                  _metricTile("1D VAR (95%)", var95, const Color(0xFFF59E0B)),
                ],
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  _metricTile("VSA FLOW", vsa, Colors.white),
                  const SizedBox(width: 8),
                  _metricTile("F&O OI BUILDUP", oi, const Color(0xFFFDE68A)),
                ],
              ),
              const SizedBox(height: 14),

              // Camarilla H5–L5 Ladder
              Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: const Color(0x18FFF8EE),
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: AppTheme.cardBorder),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      "CAMARILLA INSTITUTIONAL PIVOTS (H5–L5)",
                      style: TextStyle(color: AppTheme.cyan, fontSize: 10, fontWeight: FontWeight.w900, letterSpacing: 0.6),
                    ),
                    const SizedBox(height: 10),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        for (final k in ['h5', 'h4', 'h3', 'l3', 'l4', 'l5'])
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                            decoration: BoxDecoration(
                              color: k.startsWith('h')
                                  ? AppTheme.primaryEmerald.withOpacity(0.1)
                                  : AppTheme.dangerRose.withOpacity(0.1),
                              borderRadius: BorderRadius.circular(8),
                              border: Border.all(
                                color: k.startsWith('h')
                                    ? AppTheme.primaryEmerald.withOpacity(0.35)
                                    : AppTheme.dangerRose.withOpacity(0.35),
                              ),
                            ),
                            child: Text(
                              "${k.toUpperCase()}: ${cam[k] != null ? '₹${cam[k]}' : '--'}",
                              style: TextStyle(
                                color: k.startsWith('h') ? AppTheme.primaryEmerald : AppTheme.dangerRose,
                                fontSize: 11,
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                          ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 14),

              // L1/L2 Broker Bid-Ask Depth Summary
              if (_depth != null && _depth!['status'] == 'success') ...[
                Container(
                  padding: const EdgeInsets.all(12),
                  margin: const EdgeInsets.only(bottom: 14),
                  decoration: BoxDecoration(
                    color: const Color(0x18FFF8EE),
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: AppTheme.cardBorder),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text(
                            "L2 DEPTH (${_depth!['depth_source'] ?? 'BROKER'})",
                            style: const TextStyle(color: AppTheme.cyan, fontSize: 10, fontWeight: FontWeight.w900),
                          ),
                          if (_depth!['bid_ask_spread_pct'] != null)
                            Text(
                              "Spread ${_depth!['bid_ask_spread_pct']}%",
                              style: const TextStyle(color: AppTheme.primaryEmerald, fontSize: 10, fontWeight: FontWeight.w800),
                            ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      for (int i = 0; i < ((_depth!['bids'] as List? ?? []).length > (_depth!['asks'] as List? ?? []).length ? (_depth!['bids'] as List).length : (_depth!['asks'] as List? ?? []).length); i++)
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 2),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                i < (_depth!['bids'] as List? ?? []).length
                                    ? "Bid ₹${(_depth!['bids'][i]['price'] ?? '--')} (${_depth!['bids'][i]['quantity'] ?? 0})"
                                    : "--",
                                style: const TextStyle(color: AppTheme.primaryEmerald, fontSize: 10.5, fontWeight: FontWeight.w700),
                              ),
                              Text(
                                i < (_depth!['asks'] as List? ?? []).length
                                    ? "Ask ₹${(_depth!['asks'][i]['price'] ?? '--')} (${_depth!['asks'][i]['quantity'] ?? 0})"
                                    : "--",
                                style: const TextStyle(color: AppTheme.dangerRose, fontSize: 10.5, fontWeight: FontWeight.w700),
                              ),
                            ],
                          ),
                        ),
                    ],
                  ),
                ),
              ],
            ],

            // Action Buttons: Place Order | Strategy Backtest
            Row(
              children: [
                Expanded(
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      gradient: const LinearGradient(
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                        colors: [Color(0xFFF59E0B), Color(0xFFEF6C4D), Color(0xFFEA580C)],
                      ),
                      borderRadius: BorderRadius.circular(24),
                      border: Border.all(color: const Color(0x88FFFAF0), width: 1.2),
                      boxShadow: const [
                        BoxShadow(
                          color: Color(0x55F97316),
                          blurRadius: 18,
                          offset: Offset(0, 6),
                        ),
                      ],
                    ),
                    child: ElevatedButton.icon(
                      onPressed: () {
                        Navigator.of(context).pop();
                        TradeOrderModal.show(
                          context,
                          symbol: h.symbol,
                          currentPrice: h.currentPrice,
                          initialType: pnlPos ? 'BUY' : 'SELL',
                          targetPrice: targetStr,
                          stopLoss: slStr,
                          exchange: h.exch,
                        );
                      },
                      icon: const Icon(Icons.bolt_rounded, color: Colors.white, size: 18),
                      label: const Text("Place Order", style: TextStyle(color: Colors.white, fontWeight: FontWeight.w900)),
                      style: ElevatedButton.styleFrom(
                        backgroundColor: Colors.transparent,
                        shadowColor: Colors.transparent,
                        padding: const EdgeInsets.symmetric(vertical: 13),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
                      ),
                    ),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () {
                      Navigator.of(context).pop();
                      Navigator.of(context).push(
                        MaterialPageRoute(builder: (_) => BacktestScreen(initialSymbol: h.symbol)),
                      );
                    },
                    icon: const Icon(Icons.science_outlined, color: Color(0xFFFDE68A), size: 18),
                    label: const Text("Backtest", style: TextStyle(color: Color(0xFFFDE68A), fontWeight: FontWeight.w900)),
                    style: OutlinedButton.styleFrom(
                      backgroundColor: const Color(0x16FFF8EE),
                      side: const BorderSide(color: Color(0x55FACC15)),
                      padding: const EdgeInsets.symmetric(vertical: 13),
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
                    ),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
        ),
      ),
    );
  }

  Widget _metricTile(String label, String val, Color color) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 9),
        decoration: BoxDecoration(
          gradient: const LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: [Color(0x1EFFF8EE), Color(0x2E161311)],
          ),
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: AppTheme.cardBorder),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label, style: const TextStyle(color: AppTheme.textMuted, fontSize: 9, fontWeight: FontWeight.w800)),
            const SizedBox(height: 3),
            Text(
              val,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(color: color, fontSize: 12, fontWeight: FontWeight.w900),
            ),
          ],
        ),
      ),
    );
  }
}
