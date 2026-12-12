import 'dart:ui';
import 'package:flutter/material.dart';
import '../config/theme.dart';
import '../screens/candle_chart_screen.dart';
import '../services/api_service.dart';
import 'native_candlestick_chart.dart';

/// Modal bottom sheet that renders native Flutter CustomPainter candlesticks
/// with Camarilla levels (H4, H3, L3, L4), VWAP, and Chandelier Trailing SL.
class CandleChartModal extends StatefulWidget {
  final String symbol;

  const CandleChartModal({super.key, required this.symbol});

  static void show(BuildContext context, {required String symbol}) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (ctx) => CandleChartModal(symbol: symbol),
    );
  }

  @override
  State<CandleChartModal> createState() => _CandleChartModalState();
}

class _CandleChartModalState extends State<CandleChartModal> {
  String _selectedInterval = "5m";
  bool _isLoading = true;
  String? _errorMessage;
  Map<String, dynamic>? _candlePayload;

  static const List<String> _intervals = ["1m", "5m", "15m", "1h", "1d"];

  @override
  void initState() {
    super.initState();
    _loadChartData();
  }

  Future<void> _loadChartData() async {
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    final period = (_selectedInterval == "1d") ? "1y" : "5d";
    final data = await ApiService().fetchStockCandles(
      symbol: widget.symbol,
      interval: _selectedInterval,
      period: period,
    );

    if (!mounted) return;

    if (data == null) {
      setState(() {
        _isLoading = false;
        _errorMessage = "Unable to fetch candle data from backend.";
      });
      return;
    }

    final candles = (data['candles'] as List?) ?? [];
    if (candles.isEmpty) {
      setState(() {
        _isLoading = false;
        _errorMessage = "No historical bars available for ${widget.symbol}.";
      });
      return;
    }

    setState(() {
      _candlePayload = data;
      _isLoading = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    final rawSym = widget.symbol.trim().toUpperCase();
    final cleanSym = rawSym.replaceAll('.BO', '').replaceAll('.NS', '');
    final exchange = rawSym.endsWith('.BO') ? 'BSE' : 'NSE';
    final candles = (_candlePayload?['candles'] as List?) ?? [];
    num? lastPrice;
    num priceChange = 0.0;
    if (candles.isNotEmpty) {
      final lastBar = candles.last;
      final firstBar = candles.first;
      lastPrice = lastBar['close'];
      if (lastPrice != null && firstBar['open'] != null) {
        priceChange = (lastPrice - firstBar['open']);
      }
    }
    final isPos = priceChange >= 0;
    final camarilla = _candlePayload?['camarilla'] as Map<String, dynamic>?;

    return ClipRRect(
      borderRadius: const BorderRadius.vertical(top: Radius.circular(28)),
      child: BackdropFilter(
        filter: ImageFilter.blur(sigmaX: 28, sigmaY: 28),
        child: Container(
          height: MediaQuery.of(context).size.height * 0.88,
          decoration: const BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [
                Color(0x28FFF8EE),
                Color(0x16FFF8EE),
                Color(0x52181411),
              ],
              stops: [0.0, 0.35, 1.0],
            ),
            borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
            border: Border(
              top: BorderSide(color: AppTheme.rimSpecular, width: 1.4),
              left: BorderSide(color: AppTheme.cardBorder, width: 1),
              right: BorderSide(color: AppTheme.cardBorder, width: 1),
            ),
          ),
          child: Column(
        children: [
          // Drag Handle
          Center(
            child: Container(
              margin: const EdgeInsets.only(top: 10, bottom: 8),
              width: 40,
              height: 4,
              decoration: BoxDecoration(
                color: Colors.white.withOpacity(0.2),
                borderRadius: BorderRadius.circular(2),
              ),
            ),
          ),

          // Header Bar
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              crossAxisAlignment: CrossAxisAlignment.center,
              children: [
                // Stock Symbol & Live Price
                Expanded(
                  child: Wrap(
                    crossAxisAlignment: WrapCrossAlignment.center,
                    spacing: 6,
                    runSpacing: 4,
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1.5),
                        decoration: BoxDecoration(
                          gradient: const LinearGradient(
                            colors: [Color(0xFFF97316), Color(0xFFFACC15)],
                            begin: Alignment.topLeft,
                            end: Alignment.bottomRight,
                          ),
                          borderRadius: BorderRadius.circular(4),
                        ),
                        child: const Text(
                          'SV',
                          style: TextStyle(
                            color: Colors.white,
                            fontSize: 9.5,
                            fontWeight: FontWeight.w900,
                            letterSpacing: 0.5,
                          ),
                        ),
                      ),
                      Text(
                        cleanSym,
                        style: const TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.w900,
                          fontSize: 18,
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1.5),
                        decoration: BoxDecoration(
                          color: exchange == 'BSE' ? const Color(0xFFF59E0B).withOpacity(0.15) : AppTheme.cyan.withOpacity(0.12),
                          borderRadius: BorderRadius.circular(4),
                          border: Border.all(color: exchange == 'BSE' ? const Color(0xFFF59E0B) : AppTheme.cyan, width: 0.8),
                        ),
                        child: Text(
                          exchange,
                          style: TextStyle(
                            color: exchange == 'BSE' ? const Color(0xFFF59E0B) : AppTheme.cyan,
                            fontSize: 8.5,
                            fontWeight: FontWeight.w900,
                          ),
                        ),
                      ),
                      if (lastPrice != null) ...[
                        Text(
                          "₹${lastPrice.toStringAsFixed(2)}",
                          style: TextStyle(
                            color: isPos ? AppTheme.primaryEmerald : AppTheme.dangerRose,
                            fontWeight: FontWeight.w800,
                            fontSize: 15,
                          ),
                        ),
                        Text(
                          "(${isPos ? '+' : ''}${priceChange.toStringAsFixed(2)})",
                          style: TextStyle(
                            color: isPos ? AppTheme.primaryEmerald : AppTheme.dangerRose,
                            fontSize: 11,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
                const SizedBox(width: 8),

                // Header Actions (Full Screen & Close)
                Row(
                  children: [
                    IconButton(
                      onPressed: () {
                        Navigator.of(context).pop();
                        Navigator.of(context).push(
                          MaterialPageRoute(
                            builder: (_) => CandleChartScreen(
                              symbol: widget.symbol,
                              initialInterval: _selectedInterval,
                            ),
                          ),
                        );
                      },
                      icon: const Icon(Icons.fullscreen, color: AppTheme.cyan, size: 24),
                      tooltip: "Full Screen & Landscape",
                      padding: const EdgeInsets.only(right: 8),
                      constraints: const BoxConstraints(),
                    ),
                    IconButton(
                      onPressed: () => Navigator.of(context).pop(),
                      icon: const Icon(Icons.close, color: AppTheme.textSecondary, size: 20),
                      padding: EdgeInsets.zero,
                      constraints: const BoxConstraints(),
                    ),
                  ],
                ),
              ],
            ),
          ),

          // Timeframe Selectors Bar
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
            child: Row(
              children: [
                const Text(
                  "Timeframe:",
                  style: TextStyle(color: AppTheme.textMuted, fontSize: 11, fontWeight: FontWeight.bold),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: _intervals.map((tf) {
                    final isSelected = _selectedInterval == tf;
                    return InkWell(
                      onTap: () {
                        if (_selectedInterval != tf) {
                          setState(() => _selectedInterval = tf);
                          _loadChartData();
                        }
                      },
                      borderRadius: BorderRadius.circular(8),
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                        decoration: BoxDecoration(
                          color: isSelected ? AppTheme.cyan.withOpacity(0.18) : Colors.white.withOpacity(0.04),
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(
                            color: isSelected ? AppTheme.cyan.withOpacity(0.6) : Colors.white.withOpacity(0.08),
                          ),
                        ),
                        child: Text(
                          tf.toUpperCase(),
                          style: TextStyle(
                            color: isSelected ? AppTheme.cyan : AppTheme.textSecondary,
                            fontSize: 10.5,
                            fontWeight: isSelected ? FontWeight.w900 : FontWeight.w600,
                          ),
                        ),
                      ),
                    );
                  }).toList(),
                  ),
                ),
              ],
            ),
          ),

          // Legend Bar (Camarilla levels, VWAP, Chandelier SL)
          Container(
            margin: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
            decoration: BoxDecoration(
              color: Colors.white.withOpacity(0.03),
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: Colors.white.withOpacity(0.06)),
            ),
            child: Wrap(
              spacing: 10,
              runSpacing: 4,
              children: [
                _buildLegendItem("VWAP", const Color(0xFFF97316)),
                _buildLegendItem("Trailing Stop", const Color(0xFFF59E0B)),
                if (camarilla != null && (camarilla['h4'] ?? 0) > 0) ...[
                  if (camarilla['h5'] != null && (camarilla['h5'] ?? 0) > 0)
                    _buildLegendItem("H5: ₹${camarilla['h5']}", const Color(0xFFFACC15)),
                  _buildLegendItem("H4: ₹${camarilla['h4']}", const Color(0xFFEC4899)),
                  _buildLegendItem("H3: ₹${camarilla['h3']}", const Color(0xFF10B981)),
                  _buildLegendItem("L3: ₹${camarilla['l3']}", const Color(0xFFF97316)),
                  _buildLegendItem("L4: ₹${camarilla['l4']}", const Color(0xFFF43F5E)),
                  if (camarilla['l5'] != null && (camarilla['l5'] ?? 0) > 0)
                    _buildLegendItem("L5: ₹${camarilla['l5']}", const Color(0xFFDC2626)),
                ],
              ],
            ),
          ),

          const Divider(color: AppTheme.cardBorder, height: 1),

          // Chart Canvas / Loading / Error Body
          Expanded(
            child: _isLoading
                ? const Center(
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        SizedBox(
                          width: 32,
                          height: 32,
                          child: CircularProgressIndicator(color: AppTheme.cyan, strokeWidth: 2.5),
                        ),
                        SizedBox(height: 14),
                        Text(
                          "Loading Institutional Candles & Pivots...",
                          style: TextStyle(color: AppTheme.textSecondary, fontSize: 12),
                        ),
                      ],
                    ),
                  )
                : _errorMessage != null
                    ? Center(
                        child: Padding(
                          padding: const EdgeInsets.all(24.0),
                          child: Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              const Icon(Icons.error_outline, color: AppTheme.dangerRose, size: 40),
                              const SizedBox(height: 12),
                              Text(
                                _errorMessage!,
                                textAlign: TextAlign.center,
                                style: const TextStyle(color: AppTheme.dangerRose, fontSize: 13),
                              ),
                              const SizedBox(height: 16),
                              OutlinedButton.icon(
                                onPressed: _loadChartData,
                                icon: const Icon(Icons.refresh, size: 16, color: AppTheme.cyan),
                                label: const Text("Retry", style: TextStyle(color: AppTheme.cyan)),
                                style: OutlinedButton.styleFrom(
                                  side: const BorderSide(color: AppTheme.borderCyan),
                                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                                ),
                              ),
                            ],
                          ),
                        ),
                      )
                    : (_candlePayload != null)
                        ? NativeCandlestickChart(
                            candles: (_candlePayload!['candles'] as List?) ?? [],
                            camarilla: _candlePayload!['camarilla'] as Map<String, dynamic>?,
                          )
                        : const SizedBox.shrink(),
          ),
        ],
      ),
    ),
      ),
    );
  }

  Widget _buildLegendItem(String label, Color color) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 8,
          height: 8,
          decoration: BoxDecoration(color: color, shape: BoxShape.circle),
        ),
        const SizedBox(width: 4),
        Text(
          label,
          style: const TextStyle(color: AppTheme.textSecondary, fontSize: 10, fontWeight: FontWeight.w700),
        ),
      ],
    );
  }
}
