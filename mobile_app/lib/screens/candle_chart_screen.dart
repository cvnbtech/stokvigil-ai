import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../config/theme.dart';
import '../services/api_service.dart';
import '../widgets/native_candlestick_chart.dart';

/// Dedicated Fullscreen Native CustomPainter Candlestick & Camarilla Chart Screen.
/// Renders candles, VWAP, Chandelier SL, Camarilla levels, and touch crosshair HUD
/// with 0ms WebView boot overhead.
class CandleChartScreen extends StatefulWidget {
  final String symbol;
  final String initialInterval;

  const CandleChartScreen({
    super.key,
    required this.symbol,
    this.initialInterval = "5m",
  });

  @override
  State<CandleChartScreen> createState() => _CandleChartScreenState();
}

class _CandleChartScreenState extends State<CandleChartScreen> {
  late String _selectedInterval;
  bool _isLoading = true;
  String? _errorMessage;
  Map<String, dynamic>? _candlePayload;
  bool _isLandscape = false;

  // Real-time touch crosshair OHLC values
  Map<String, dynamic>? _crosshairData;

  // Indicator Visibility Toggles
  bool _showCamarilla = true;
  bool _showVwap = true;
  bool _showChandelier = true;
  bool _showVolume = true;

  static const List<String> _intervals = ["1m", "5m", "15m", "1h", "1d"];

  @override
  void initState() {
    super.initState();
    _selectedInterval = widget.initialInterval;
    _loadChartData();
  }

  @override
  void dispose() {
    // Reset orientation to portrait on exit
    SystemChrome.setPreferredOrientations([
      DeviceOrientation.portraitUp,
      DeviceOrientation.portraitDown,
    ]);
    super.dispose();
  }

  Future<void> _loadChartData() async {
    if (!mounted) return;
    setState(() {
      _isLoading = true;
      _errorMessage = null;
      _crosshairData = null;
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

  void _toggleOrientation() {
    setState(() {
      _isLandscape = !_isLandscape;
    });

    if (_isLandscape) {
      SystemChrome.setPreferredOrientations([
        DeviceOrientation.landscapeLeft,
        DeviceOrientation.landscapeRight,
      ]);
    } else {
      SystemChrome.setPreferredOrientations([
        DeviceOrientation.portraitUp,
        DeviceOrientation.portraitDown,
      ]);
    }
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

    // Determine values to show in HUD (Crosshair or Latest Bar)
    final hudOpen = _crosshairData?['open'] ?? (candles.isNotEmpty ? candles.last['open'] : null);
    final hudHigh = _crosshairData?['high'] ?? (candles.isNotEmpty ? candles.last['high'] : null);
    final hudLow = _crosshairData?['low'] ?? (candles.isNotEmpty ? candles.last['low'] : null);
    final hudClose = _crosshairData?['close'] ?? lastPrice;
    final hudVol = _crosshairData?['volume'] ?? (candles.isNotEmpty ? candles.last['volume'] : null);

    return Scaffold(
      backgroundColor: const Color(0xFF161311),
      body: SafeArea(
        child: Column(
          children: [
            // Top Bar: Symbol, Live Price, Controls, Landscape Rotate
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              decoration: const BoxDecoration(
                color: Color(0xFF161311),
                border: Border(bottom: BorderSide(color: Color(0x15FFFFFF), width: 1)),
              ),
              child: Row(
                children: [
                  // Back Button
                  IconButton(
                    icon: const Icon(Icons.arrow_back, color: Colors.white, size: 20),
                    onPressed: () => Navigator.of(context).pop(),
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(),
                  ),
                  const SizedBox(width: 8),

                  // Symbol & Change
                  Expanded(
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.baseline,
                      textBaseline: TextBaseline.alphabetic,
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
                              fontSize: 9,
                              fontWeight: FontWeight.w900,
                              letterSpacing: 0.5,
                            ),
                          ),
                        ),
                        const SizedBox(width: 6),
                        Text(
                          cleanSym,
                          style: const TextStyle(
                            color: Colors.white,
                            fontWeight: FontWeight.w900,
                            fontSize: 16,
                          ),
                        ),
                        const SizedBox(width: 6),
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
                          const SizedBox(width: 6),
                          Text(
                            "₹${lastPrice.toStringAsFixed(2)}",
                            style: TextStyle(
                              color: isPos ? AppTheme.primaryEmerald : AppTheme.dangerRose,
                              fontWeight: FontWeight.w800,
                              fontSize: 14,
                            ),
                          ),
                          const SizedBox(width: 4),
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

                  // Refresh Button
                  IconButton(
                    icon: const Icon(Icons.refresh, color: AppTheme.cyan, size: 18),
                    onPressed: _loadChartData,
                    tooltip: "Reload Candles",
                    padding: const EdgeInsets.symmetric(horizontal: 6),
                    constraints: const BoxConstraints(),
                  ),

                  // Rotate / Landscape Button
                  IconButton(
                    icon: Icon(
                      _isLandscape ? Icons.stay_current_portrait : Icons.screen_rotation,
                      color: AppTheme.cyan,
                      size: 19,
                    ),
                    onPressed: _toggleOrientation,
                    tooltip: _isLandscape ? "Portrait View" : "Landscape View",
                    padding: const EdgeInsets.symmetric(horizontal: 6),
                    constraints: const BoxConstraints(),
                  ),
                ],
              ),
            ),

            // Live Crosshair OHLCV HUD Bar
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
              color: const Color(0xFF0D1424),
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    if (_crosshairData?['isHover'] == true) ...[
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1.5),
                        margin: const EdgeInsets.only(right: 8),
                        decoration: BoxDecoration(
                          color: AppTheme.cyan.withOpacity(0.2),
                          borderRadius: BorderRadius.circular(4),
                          border: Border.all(color: AppTheme.cyan.withOpacity(0.4)),
                        ),
                        child: const Text(
                          "TOUCH HUD",
                          style: TextStyle(color: AppTheme.cyan, fontSize: 9, fontWeight: FontWeight.w900),
                        ),
                      ),
                    ],
                    _buildHudItem("O", hudOpen),
                    _buildHudItem("H", hudHigh),
                    _buildHudItem("L", hudLow),
                    _buildHudItem("C", hudClose),
                    if (hudVol != null) ...[
                      const SizedBox(width: 8),
                      Text(
                        "Vol: ${_formatVolume(hudVol)}",
                        style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 10.5, fontWeight: FontWeight.w600),
                      ),
                    ],
                  ],
                ),
              ),
            ),

            // Timeframe & Indicator Toggles Bar (Compact)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
              decoration: const BoxDecoration(
                color: Color(0xFF161311),
                border: Border(bottom: BorderSide(color: Color(0x10FFFFFF), width: 1)),
              ),
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    // Timeframe Selector Pills
                    ..._intervals.map((tf) {
                      final isSelected = _selectedInterval == tf;
                      return GestureDetector(
                        onTap: () {
                          if (_selectedInterval != tf) {
                            setState(() => _selectedInterval = tf);
                            _loadChartData();
                          }
                        },
                        child: Container(
                          margin: const EdgeInsets.only(right: 6),
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3.5),
                          decoration: BoxDecoration(
                            color: isSelected ? AppTheme.cyan.withOpacity(0.2) : Colors.white.withOpacity(0.04),
                            borderRadius: BorderRadius.circular(6),
                            border: Border.all(
                              color: isSelected ? AppTheme.cyan : Colors.white.withOpacity(0.08),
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
                    }),

                    const SizedBox(width: 10),
                    Container(height: 14, width: 1, color: Colors.white24),
                    const SizedBox(width: 10),

                    // Indicator Toggles
                    _buildIndicatorChip("Camarilla", _showCamarilla, const Color(0xFFEC4899), () {
                      setState(() => _showCamarilla = !_showCamarilla);
                    }),
                    _buildIndicatorChip("VWAP", _showVwap, const Color(0xFFF97316), () {
                      setState(() => _showVwap = !_showVwap);
                    }),
                    _buildIndicatorChip("Chandelier SL", _showChandelier, const Color(0xFFF59E0B), () {
                      setState(() => _showChandelier = !_showChandelier);
                    }),
                    _buildIndicatorChip("Volume", _showVolume, const Color(0xFF10B981), () {
                      setState(() => _showVolume = !_showVolume);
                    }),
                  ],
                ),
              ),
            ),

            // Dynamic Chart Canvas Area (Fills remaining 100% resolution)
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
                              showCamarilla: _showCamarilla,
                              showVwap: _showVwap,
                              showChandelier: _showChandelier,
                              showVolume: _showVolume,
                              onCrosshairChanged: (d) => setState(() => _crosshairData = d),
                            )
                          : const SizedBox.shrink(),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildHudItem(String label, dynamic val) {
    final str = (val is num) ? "₹${val.toStringAsFixed(2)}" : "-";
    return Padding(
      padding: const EdgeInsets.only(right: 10),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text("$label: ", style: const TextStyle(color: Color(0xFF64748B), fontSize: 10.5, fontWeight: FontWeight.bold)),
          Text(str, style: const TextStyle(color: Color(0xFFE2E8F0), fontSize: 10.5, fontWeight: FontWeight.w800)),
        ],
      ),
    );
  }

  Widget _buildIndicatorChip(String label, bool isEnabled, Color accentColor, VoidCallback onTap) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        margin: const EdgeInsets.only(right: 6),
        padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
        decoration: BoxDecoration(
          color: isEnabled ? accentColor.withOpacity(0.18) : Colors.white.withOpacity(0.02),
          borderRadius: BorderRadius.circular(6),
          border: Border.all(
            color: isEnabled ? accentColor : Colors.white.withOpacity(0.08),
          ),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 6,
              height: 6,
              decoration: BoxDecoration(
                color: isEnabled ? accentColor : Colors.grey,
                shape: BoxShape.circle,
              ),
            ),
            const SizedBox(width: 4),
            Text(
              label,
              style: TextStyle(
                color: isEnabled ? Colors.white : AppTheme.textMuted,
                fontSize: 10,
                fontWeight: isEnabled ? FontWeight.w800 : FontWeight.normal,
              ),
            ),
          ],
        ),
      ),
    );
  }

  String _formatVolume(dynamic vol) {
    if (vol is! num) return "-";
    if (vol >= 10000000) return "${(vol / 10000000).toStringAsFixed(2)}Cr";
    if (vol >= 100000) return "${(vol / 100000).toStringAsFixed(2)}L";
    if (vol >= 1000) return "${(vol / 1000).toStringAsFixed(1)}K";
    return vol.toString();
  }
}
