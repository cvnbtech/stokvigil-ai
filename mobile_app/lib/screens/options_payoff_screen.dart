import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../config/theme.dart';
import '../services/api_service.dart';
import '../services/supabase_service.dart';

class OptionsPayoffScreen extends StatefulWidget {
  const OptionsPayoffScreen({super.key});

  @override
  State<OptionsPayoffScreen> createState() => _OptionsPayoffScreenState();
}

class _OptionsPayoffScreenState extends State<OptionsPayoffScreen> {
  final _underlyingController = TextEditingController(text: 'NIFTY');
  final _spotController = TextEditingController(text: '24500');
  final _dteController = TextEditingController(text: '7');
  List<Map<String, dynamic>> _legs = [
    {'option_type': 'CE', 'action': 'BUY', 'strike': 24500.0, 'lots': 1, 'lot_size': 75, 'iv_pct': 14.0},
    {'option_type': 'CE', 'action': 'SELL', 'strike': 24800.0, 'lots': 1, 'lot_size': 75, 'iv_pct': 14.0},
  ];
  bool _loading = false;
  bool _chainLoading = false;
  bool _marginLoading = false;
  bool _basketBusy = false;
  bool _basketIsPaper = true;
  String? _selectedExpiry;
  Map<String, dynamic>? _chainData;
  Map<String, dynamic>? _marginPreview;
  String? _basketMessage;
  String? _error;
  Map<String, dynamic>? _result;

  @override
  void dispose() {
    _underlyingController.dispose();
    _spotController.dispose();
    _dteController.dispose();
    super.dispose();
  }

  Future<void> _loadOptionChain([String? expiry]) async {
    final sym = _underlyingController.text.trim().toUpperCase();
    if (sym.isEmpty) return;
    setState(() {
      _chainLoading = true;
      _error = null;
    });
    final data = await ApiService().fetchOptionsChain(sym, expiry: expiry);
    if (!mounted) return;
    setState(() {
      _chainLoading = false;
      if (data != null && data['status'] == 'success') {
        _chainData = data;
        if (data['spot_price'] != null) {
          _spotController.text = data['spot_price'].toString();
        }
        _selectedExpiry = data['expiry_date']?.toString();
      } else {
        _error = data?['message']?.toString() ?? 'Live NSE option chain unavailable right now.';
      }
    });
  }

  void _addLegFromChain(double strike, String opt, String action, double ltp, double iv) {
    final sym = _underlyingController.text.trim().toUpperCase();
    final lotSz = sym == 'BANKNIFTY' ? 15 : 75;
    setState(() {
      if (_legs.length >= 12) _legs.removeAt(0);
      _legs.add({
        'option_type': opt,
        'action': action,
        'strike': strike,
        if (ltp > 0) 'premium': ltp,
        'lots': 1,
        'lot_size': lotSz,
        'iv_pct': iv > 1 ? iv : 14.0,
        if (_selectedExpiry != null) 'expiry': _selectedExpiry,
      });
    });
  }

  Future<void> _executeBasket() async {
    final user = SupabaseService().currentUser;
    if (user == null) {
      setState(() => _error = 'Sign in required before executing a strategy basket.');
      return;
    }
    final sym = _underlyingController.text.trim().toUpperCase();
    setState(() {
      _basketBusy = true;
      _error = null;
      _basketMessage = null;
    });
    final res = await ApiService().placeBasketOrder(
      userId: user.id,
      isPaper: _basketIsPaper,
      strategyName: '$sym (${_legs.length}L)',
      legs: _legs.map((l) => {
        'symbol': sym.isEmpty ? 'NIFTY' : sym,
        'exchange': 'NFO',
        'action': l['action'],
        'order_type': 'LIMIT',
        'quantity': math.max(1, ((l['lots'] as int? ?? 1) * (l['lot_size'] as int? ?? 75))),
        'price': (l['premium'] as num?)?.toDouble() ?? 100.0,
        'product': 'margin',
        if (_selectedExpiry != null) 'expiry': _selectedExpiry,
        'strike': l['strike'],
        'option_type': l['option_type'],
      }).toList(),
    );
    if (!mounted) return;
    setState(() {
      _basketBusy = false;
      if (res != null && res['status'] == 'success') {
        final bid = (res['basket_id']?.toString() ?? '').padRight(8).substring(0, 8).trim();
        _basketMessage = 'Basket $bid placed (${_legs.length} legs • ${_basketIsPaper ? 'Paper' : 'Live'})';
      } else {
        _error = res?['detail']?.toString() ?? 'Failed to execute strategy basket.';
      }
    });
  }

  void _applyPreset(String preset) {
    final spot = double.tryParse(_spotController.text.trim()) ?? 24500.0;
    final s = (spot / 100.0).round() * 100.0;
    setState(() {
      if (preset == 'long_call') {
        _legs = [{'option_type': 'CE', 'action': 'BUY', 'strike': s, 'lots': 1, 'lot_size': 75, 'iv_pct': 14.0}];
      } else if (preset == 'bull_call') {
        _legs = [
          {'option_type': 'CE', 'action': 'BUY', 'strike': s, 'lots': 1, 'lot_size': 75, 'iv_pct': 14.0},
          {'option_type': 'CE', 'action': 'SELL', 'strike': s + 300, 'lots': 1, 'lot_size': 75, 'iv_pct': 14.0},
        ];
      } else {
        _legs = [
          {'option_type': 'PE', 'action': 'SELL', 'strike': s - 200, 'lots': 1, 'lot_size': 75, 'iv_pct': 15.0},
          {'option_type': 'PE', 'action': 'BUY', 'strike': s - 400, 'lots': 1, 'lot_size': 75, 'iv_pct': 15.0},
          {'option_type': 'CE', 'action': 'SELL', 'strike': s + 200, 'lots': 1, 'lot_size': 75, 'iv_pct': 14.0},
          {'option_type': 'CE', 'action': 'BUY', 'strike': s + 400, 'lots': 1, 'lot_size': 75, 'iv_pct': 14.0},
        ];
      }
    });
  }

  Future<void> _previewMargin([bool? isPaperOverride]) async {
    final user = SupabaseService().currentUser;
    if (user == null || _legs.isEmpty) return;
    setState(() => _marginLoading = true);
    final sym = _underlyingController.text.trim().toUpperCase();
    final usePaper = isPaperOverride ?? _basketIsPaper;
    String activeBroker = 'icici';
    if (!usePaper) {
      try {
        final credStatus = await ApiService().fetchUserCredentials(user.id);
        final b = (credStatus?['broker_id'] ?? credStatus?['broker'] ?? '').toString().toLowerCase();
        if (b.isNotEmpty) activeBroker = b;
      } catch (_) {}
    }
    final res = await ApiService().previewBasketMargin(
      brokerId: usePaper ? 'paper' : activeBroker,
      userId: user.id,
      isPaper: usePaper,
      legs: _legs.map((l) => {
        'symbol': sym.isEmpty ? 'NIFTY' : sym,
        'exchange': 'NFO',
        'action': l['action'],
        'order_type': 'LIMIT',
        'quantity': math.max(1, ((l['lots'] as int? ?? 1) * (l['lot_size'] as int? ?? (_chainData?['lot_size'] as int? ?? 1)))),
        'price': (l['premium'] as num?)?.toDouble() ?? 100.0,
        'product': 'margin',
        if (_selectedExpiry != null) 'expiry': _selectedExpiry,
        'strike': l['strike'],
        'option_type': l['option_type'],
      }).toList(),
    );
    if (!mounted) return;
    setState(() {
      _marginLoading = false;
      if (res != null && res['status'] == 'success') {
        _marginPreview = res;
      }
    });
  }

  Future<void> _calculate() async {
    final spot = double.tryParse(_spotController.text.trim()) ?? 24500.0;
    final dte = double.tryParse(_dteController.text.trim()) ?? 7.0;
    setState(() {
      _loading = true;
      _error = null;
    });
    final res = await ApiService().evaluateOptionsPayoff(
      spot: spot,
      daysToExpiry: dte,
      legs: _legs.map((l) => {...l, 'expiry_days': dte}).toList(),
    );
    if (!mounted) return;
    setState(() {
      _loading = false;
      if (res != null && res['status'] == 'success') {
        _result = res;
      } else {
        _error = res?['detail']?.toString() ?? 'Payoff calculation unavailable.';
      }
    });
    _previewMargin();
  }

  @override
  Widget build(BuildContext context) {
    final greeks = (_result?['net_greeks'] as Map?) ?? {};
    final curve = (_result?['payoff_curve'] as List?) ?? [];

    return Scaffold(
      backgroundColor: AppTheme.darkBackground,
      appBar: AppBar(
        backgroundColor: AppTheme.darkBackground,
        elevation: 0,
        title: const Text(
          "Options Profit & Risk",
          style: TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w900),
        ),
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              Expanded(child: _inputBox("UNDERLYING (F&O)", _underlyingController, numeric: false)),
              const SizedBox(width: 8),
              ElevatedButton(
                onPressed: _chainLoading ? null : () => _loadOptionChain(),
                style: ElevatedButton.styleFrom(
                  backgroundColor: const Color(0xFFFACC15).withOpacity(0.25),
                  foregroundColor: const Color(0xFFFDE68A),
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 16),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                ),
                child: Text(_chainLoading ? "Loading..." : "📊 Live Chain", style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 11.5)),
              ),
            ],
          ),
          if (_chainData != null && _chainData!['chain'] is List) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: const Color(0xFF161311),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: AppTheme.cardBorder),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    "PCR: ${_chainData!['pcr']} • Max Pain: ₹${_chainData!['max_pain_strike']} • Tap CE/PE B or S",
                    style: const TextStyle(color: AppTheme.cyan, fontSize: 10.5, fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 6),
                  ...((_chainData!['chain'] as List).take(8).map((row) {
                    final strike = (row['strike'] as num?)?.toDouble() ?? 0.0;
                    final ceLtp = (row['ce_ltp'] as num?)?.toDouble() ?? 0.0;
                    final ceIv = (row['ce_iv'] as num?)?.toDouble() ?? 14.0;
                    final peLtp = (row['pe_ltp'] as num?)?.toDouble() ?? 0.0;
                    final peIv = (row['pe_iv'] as num?)?.toDouble() ?? 14.0;
                    return Padding(
                      padding: const EdgeInsets.symmetric(vertical: 3),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          GestureDetector(
                            onTap: () => _addLegFromChain(strike, 'CE', 'BUY', ceLtp, ceIv),
                            child: Text("B CE ₹$ceLtp", style: const TextStyle(color: AppTheme.primaryEmerald, fontSize: 10.5, fontWeight: FontWeight.w800)),
                          ),
                          Text("${strike.toStringAsFixed(0)}", style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w900)),
                          GestureDetector(
                            onTap: () => _addLegFromChain(strike, 'PE', 'SELL', peLtp, peIv),
                            child: Text("S PE ₹$peLtp", style: const TextStyle(color: AppTheme.dangerRose, fontSize: 10.5, fontWeight: FontWeight.w800)),
                          ),
                        ],
                      ),
                    );
                  })),
                ],
              ),
            ),
          ],
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            children: [
              ActionChip(
                label: const Text("Long Call", style: TextStyle(color: AppTheme.cyan, fontSize: 11, fontWeight: FontWeight.w800)),
                backgroundColor: const Color(0xFF161311),
                onPressed: () => _applyPreset('long_call'),
              ),
              ActionChip(
                label: const Text("Bull Call Spread", style: TextStyle(color: AppTheme.cyan, fontSize: 11, fontWeight: FontWeight.w800)),
                backgroundColor: const Color(0xFF161311),
                onPressed: () => _applyPreset('bull_call'),
              ),
              ActionChip(
                label: const Text("Iron Condor", style: TextStyle(color: Color(0xFFFDE68A), fontSize: 11, fontWeight: FontWeight.w800)),
                backgroundColor: const Color(0xFF161311),
                onPressed: () => _applyPreset('iron_condor'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: _inputBox("SPOT PRICE", _spotController),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _inputBox("DTE (DAYS)", _dteController),
              ),
            ],
          ),
          const SizedBox(height: 12),
          for (final leg in _legs)
            Container(
              margin: const EdgeInsets.only(bottom: 6),
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              decoration: BoxDecoration(
                color: const Color(0xFF161311),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: AppTheme.cardBorder),
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Text(
                    "${leg['action']} ${leg['strike']} ${leg['option_type']}",
                    style: TextStyle(
                      color: leg['action'] == 'BUY' ? AppTheme.primaryEmerald : AppTheme.dangerRose,
                      fontWeight: FontWeight.w900,
                      fontSize: 12.5,
                    ),
                  ),
                  Text(
                    "${leg['lots']} lot (qty ${(leg['lots'] as int) * (leg['lot_size'] as int)})",
                    style: const TextStyle(color: AppTheme.textSecondary, fontSize: 11),
                  ),
                ],
              ),
            ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: ElevatedButton(
                  onPressed: _loading ? null : _calculate,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: AppTheme.cyan,
                    foregroundColor: Colors.black,
                    padding: const EdgeInsets.symmetric(vertical: 13),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                  ),
                  child: Text(
                    _loading ? "Computing..." : "⚡ Payoff",
                    style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 12.5),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              OutlinedButton(
                onPressed: () {
                  final next = !_basketIsPaper;
                  setState(() => _basketIsPaper = next);
                  _previewMargin(next);
                },
                style: OutlinedButton.styleFrom(
                  side: const BorderSide(color: AppTheme.cardBorder),
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 13),
                ),
                child: Text(
                  _basketIsPaper ? "🧪 Paper" : "⚡ Live",
                  style: TextStyle(
                    color: _basketIsPaper ? const Color(0xFFFDE68A) : AppTheme.primaryEmerald,
                    fontWeight: FontWeight.w800,
                    fontSize: 11,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: OutlinedButton(
                  onPressed: (_basketBusy || _legs.isEmpty) ? null : _executeBasket,
                  style: OutlinedButton.styleFrom(
                    side: const BorderSide(color: AppTheme.primaryEmerald),
                    padding: const EdgeInsets.symmetric(vertical: 13),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                  ),
                  child: Text(
                    _basketBusy ? "Sending..." : "🧺 Execute (${_legs.length}L)",
                    style: const TextStyle(color: AppTheme.primaryEmerald, fontWeight: FontWeight.w900, fontSize: 12),
                  ),
                ),
              ),
            ],
          ),
          if (_marginLoading) ...[
            const SizedBox(height: 10),
            const LinearProgressIndicator(color: AppTheme.cyan, minHeight: 2),
          ] else if (_marginPreview != null) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: const Color(0xFF161311),
                borderRadius: BorderRadius.circular(12),
                border: Border.all(
                  color: _marginPreview!['sufficient_funds'] == false
                      ? AppTheme.dangerRose
                      : const Color(0xFFF59E0B).withOpacity(0.5),
                ),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                        "💰 Margin (${(_marginPreview!['broker_id'] ?? '').toString().toUpperCase()} • Buy-Hedge-First)",
                        style: const TextStyle(color: Color(0xFFFBBF24), fontSize: 10.5, fontWeight: FontWeight.w900),
                      ),
                      if (_marginPreview!['utilization_pct'] != null)
                        Text(
                          "Util ${_marginPreview!['utilization_pct']}%",
                          style: TextStyle(
                            color: _marginPreview!['sufficient_funds'] == false ? AppTheme.dangerRose : AppTheme.primaryEmerald,
                            fontSize: 10.5,
                            fontWeight: FontWeight.w900,
                          ),
                        ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text(
                    "Final: ₹${_marginPreview!['final_margin_inr']} • Hedge Saved: ₹${_marginPreview!['hedge_benefit_inr']} • Initial: ₹${_marginPreview!['initial_margin_inr']}",
                    style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w700),
                  ),
                ],
              ),
            ),
          ],
          if (_basketMessage != null) ...[
            const SizedBox(height: 10),
            Text(_basketMessage!, style: const TextStyle(color: AppTheme.primaryEmerald, fontSize: 12, fontWeight: FontWeight.w700)),
          ],
          if (_error != null) ...[
            const SizedBox(height: 10),
            Text(_error!, style: const TextStyle(color: AppTheme.dangerRose, fontSize: 12)),
          ],
          if (_result != null) ...[
            const SizedBox(height: 16),
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: const Color(0xFF161311),
                borderRadius: BorderRadius.circular(14),
                border: Border.all(color: AppTheme.borderCyan),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                        "Max Profit: +₹${_result!['max_profit']}",
                        style: const TextStyle(color: AppTheme.primaryEmerald, fontWeight: FontWeight.w900, fontSize: 12.5),
                      ),
                      Text(
                        "Max Loss: ₹${_result!['max_loss']}",
                        style: const TextStyle(color: AppTheme.dangerRose, fontWeight: FontWeight.w900, fontSize: 12.5),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text(
                    "Est. Margin: ₹${_result!['estimated_margin_inr']} • Breakevens: ${(_result!['breakevens'] as List? ?? []).join(', ')}",
                    style: const TextStyle(color: AppTheme.textSecondary, fontSize: 11),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    "Net Greeks — Δ ${greeks['delta']} • Θ ${greeks['theta_daily']} • ν ${greeks['vega']}",
                    style: const TextStyle(color: AppTheme.cyan, fontSize: 11, fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 12),
                  SizedBox(
                    height: 150,
                    width: double.infinity,
                    child: CustomPaint(painter: _PayoffPainter(curve)),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _inputBox(String label, TextEditingController ctrl, {bool numeric = true}) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: const Color(0xFF161311),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.cardBorder),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: const TextStyle(color: AppTheme.textMuted, fontSize: 9.5, fontWeight: FontWeight.w800)),
          TextField(
            controller: ctrl,
            keyboardType: numeric ? TextInputType.number : TextInputType.text,
            style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w900, fontSize: 14),
            decoration: const InputDecoration(border: InputBorder.none, isDense: true),
          ),
        ],
      ),
    );
  }
}

class _PayoffPainter extends CustomPainter {
  final List<dynamic> curve;
  _PayoffPainter(this.curve);

  @override
  void paint(Canvas canvas, Size size) {
    if (curve.length < 2) return;
    double minY = 0;
    double maxY = 1;
    for (final pt in curve) {
      final e = (pt['expiry_pnl'] as num?)?.toDouble() ?? 0.0;
      final t = (pt['t0_pnl'] as num?)?.toDouble() ?? 0.0;
      minY = math.min(minY, math.min(e, t));
      maxY = math.max(maxY, math.max(e, t));
    }
    final rangeY = math.max(1.0, maxY - minY);
    double yFor(double v) => size.height - ((v - minY) / rangeY) * size.height;

    final zeroY = yFor(0);
    canvas.drawLine(Offset(0, zeroY), Offset(size.width, zeroY), Paint()..color = Colors.white24..strokeWidth = 1);

    final expPath = Path();
    final t0Path = Path();
    for (int i = 0; i < curve.length; i++) {
      final x = (i / (curve.length - 1)) * size.width;
      final ey = yFor((curve[i]['expiry_pnl'] as num?)?.toDouble() ?? 0.0);
      final ty = yFor((curve[i]['t0_pnl'] as num?)?.toDouble() ?? 0.0);
      if (i == 0) {
        expPath.moveTo(x, ey);
        t0Path.moveTo(x, ty);
      } else {
        expPath.lineTo(x, ey);
        t0Path.lineTo(x, ty);
      }
    }
    canvas.drawPath(expPath, Paint()..color = AppTheme.primaryEmerald..style = PaintingStyle.stroke..strokeWidth = 2.0);
    canvas.drawPath(t0Path, Paint()..color = AppTheme.cyan..style = PaintingStyle.stroke..strokeWidth = 1.4);
  }

  @override
  bool shouldRepaint(covariant _PayoffPainter oldDelegate) => true;
}
