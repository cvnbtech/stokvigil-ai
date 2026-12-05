import 'dart:async';
import 'package:flutter/foundation.dart';
import '../services/api_service.dart';
import '../services/supabase_service.dart';

bool isIndianMarketOpen() {
  final nowUtc = DateTime.now().toUtc();
  final ist = nowUtc.add(const Duration(hours: 5, minutes: 30));
  if (ist.weekday == DateTime.saturday || ist.weekday == DateTime.sunday) {
    return false;
  }
  final minutes = ist.hour * 60 + ist.minute;
  const marketOpen = 9 * 60 + 15;
  const marketClose = 15 * 60 + 30;
  return minutes >= marketOpen && minutes <= marketClose;
}


class WatchlistProvider extends ChangeNotifier {
  List<Map<String, dynamic>> _watchlist = [];
  bool _isLoading = true;
  bool _autoSync = false;
  String? _currentUserId;

  StreamSubscription<List<Map<String, dynamic>>>? _watchlistSub;
  StreamSubscription<Map<String, dynamic>>? _quoteStreamSub;
  final Map<String, Map<String, dynamic>> _pendingTicks = {};
  Timer? _coalesceTimer;
  final Map<String, Timer> _flashTimers = {};
  bool _isStreamActive = false;
  String _activeStreamSymbolsKey = '';
  int _streamReconnectAttempts = 0;
  Timer? _streamReconnectTimer;
  Timer? _refreshTimer;

  List<Map<String, dynamic>> get watchlist => _watchlist;
  bool get isLoading => _isLoading;
  bool get autoSync => _autoSync;
  bool get isMarketOpen => isIndianMarketOpen();
  bool get isStreamActive => _isStreamActive;

  void _scheduleNextPoll() {
    _refreshTimer?.cancel();
    if (_currentUserId == null || _currentUserId!.isEmpty) return;

    final isOpen = isIndianMarketOpen();
    // If live SSE stream is active, poll infrequently (2m) as safety net.
    // If inactive, poll every 30s during market hours, 5m off-market.
    final delay = _isStreamActive
        ? const Duration(minutes: 2)
        : (isOpen ? const Duration(seconds: 30) : const Duration(minutes: 5));

    _refreshTimer = Timer(delay, () async {
      await refreshQuotesOnly();
      _scheduleNextPoll();
    });
  }

  void initialize(String? userId) {
    if (_currentUserId == userId && _watchlistSub != null) {
      return;
    }
    _currentUserId = userId;
    _watchlistSub?.cancel();
    _refreshTimer?.cancel();

    if (userId == null || userId.isEmpty) {
      _watchlist = [];
      _isLoading = false;
      notifyListeners();
      return;
    }

    _loadInitialData(userId);
    _subscribeToWatchlist();

    // Market-aware periodic quote refresh (30s during market hours, 5m off-market)
    _scheduleNextPoll();
  }

  void clear() {
    _watchlistSub?.cancel();
    _refreshTimer?.cancel();
    _quoteStreamSub?.cancel();
    _streamReconnectTimer?.cancel();
    _watchlistSub = null;
    _refreshTimer = null;
    _quoteStreamSub = null;
    _streamReconnectTimer = null;
    _isStreamActive = false;
    _activeStreamSymbolsKey = '';
    _streamReconnectAttempts = 0;
    for (final t in _flashTimers.values) {
      t.cancel();
    }
    _flashTimers.clear();
    _currentUserId = null;
    _watchlist = [];
    _isLoading = false;
    notifyListeners();
  }

  Future<void> loadWatchlist([String? userId]) async {
    final uid = userId ?? _currentUserId ?? SupabaseService().client.auth.currentUser?.id;
    if (uid != null && uid.isNotEmpty) {
      _currentUserId = uid;
      await _loadInitialData(uid);
    }
  }

  Future<void> _loadInitialData(String userId) async {
    _isLoading = true;
    notifyListeners();

    try {
      final profile = await SupabaseService().fetchUserProfile();
      if (profile != null) {
        _autoSync = profile.dematAutoSync;
      }

      final items = await SupabaseService().fetchWatchlist();
      final updated = <Map<String, dynamic>>[];
      for (final item in items) {
        final sym = (item['symbol']?.toString() ?? '').toUpperCase();
        final cleanSym = sym.replaceAll(RegExp(r'\.(BO|NS)$'), '');
        final cached = ApiService.getCachedQuote(cleanSym) ?? ApiService.getCachedQuote(sym);
        final map = Map<String, dynamic>.from(item);
        if (cached != null && (cached['price'] as num? ?? 0) > 0) {
          _applyQuoteToItem(map, cached);
        }
        updated.add(map);
      }
      _watchlist = updated;
      _isLoading = false;
      notifyListeners();

      // Launch Institutional Sub-Millisecond SSE Live Stream
      _startQuoteStream();

      // Trigger background quotes refresh
      await refreshQuotesOnly();
    } catch (e) {
      debugPrint("Error loading initial watchlist in provider: $e");
      _isLoading = false;
      notifyListeners();
    }
  }

  void _subscribeToWatchlist() {
    _watchlistSub = SupabaseService().streamWatchlist().listen((liveData) {
      final updated = <Map<String, dynamic>>[];
      for (final item in liveData) {
        final sym = (item['symbol']?.toString() ?? '').toUpperCase();
        final cleanSym = sym.replaceAll(RegExp(r'\.(BO|NS)$'), '');

        final existing = _watchlist.firstWhere(
          (w) => (w['symbol']?.toString() ?? '').toUpperCase() == sym ||
                 (w['symbol']?.toString() ?? '').toUpperCase() == cleanSym,
          orElse: () => <String, dynamic>{},
        );
        final cached = ApiService.getCachedQuote(cleanSym) ?? ApiService.getCachedQuote(sym);

        final merged = Map<String, dynamic>.from(item);
        if (existing.isNotEmpty && (existing['price'] as num? ?? 0) > 0) {
          merged['price'] = existing['price'];
          merged['chg'] = existing['chg'];
          merged['is_positive'] = existing['is_positive'];
          merged['signal'] = existing['signal'];
          merged['target'] = existing['target'];
          merged['stop_loss'] = existing['stop_loss'];
          merged['trailing_sl'] = existing['trailing_sl'];
          merged['is_high_beta'] = existing['is_high_beta'];
          merged['volatility_regime'] = existing['volatility_regime'];
          merged['camarilla_levels'] = existing['camarilla_levels'];
          merged['camarilla_open_type'] = existing['camarilla_open_type'];
          merged['camarilla_cluster'] = existing['camarilla_cluster'];
          merged['candlestick_patterns'] = existing['candlestick_patterns'];
          merged['derivatives'] = existing['derivatives'];
          merged['sector_rs'] = existing['sector_rs'];
          merged['event_risk'] = existing['event_risk'];
          merged['liquidity_info'] = existing['liquidity_info'];
          merged['overnight_risk'] = existing['overnight_risk'];
          merged['name'] = existing['name'] ?? merged['name'];
          merged['exchange'] = existing['exchange'] ?? merged['exchange'];
        } else if (cached != null && (cached['price'] as num? ?? 0) > 0) {
          _applyQuoteToItem(merged, cached);
        }
        updated.add(merged);
      }
      _watchlist = updated;
      _isLoading = false;
      notifyListeners();

      // Keep live SSE stream updated with latest symbols
      _startQuoteStream();
    });
  }

  Future<void> refreshQuotesOnly() async {
    if (_watchlist.isEmpty) return;
    final symbols = _watchlist
        .map((item) => (item['symbol']?.toString() ?? '').toUpperCase())
        .where((s) => s.isNotEmpty)
        .toList();
    if (symbols.isEmpty) return;

    try {
      final liveQuotes = await ApiService().fetchBatchQuotes(symbols);
      bool hasFlashes = false;
      for (var item in _watchlist) {
        final sym = (item['symbol']?.toString() ?? '').toUpperCase();
        final cleanSym = sym.replaceAll(RegExp(r'\.(BO|NS)$'), '');
        final q = liveQuotes[sym] ?? liveQuotes[cleanSym];
        if (q != null && q is Map<String, dynamic>) {
          _applyQuoteToItem(item, q);
          if (item['tick_direction'] != null) {
            hasFlashes = true;
          }
        }
      }
      notifyListeners();

      if (hasFlashes) {
        Timer(const Duration(milliseconds: 1200), () {
          for (var item in _watchlist) {
            item.remove('tick_direction');
          }
          notifyListeners();
        });
      }
    } catch (e) {
      debugPrint("Error in WatchlistProvider.refreshQuotesOnly: $e");
    }
  }

  void _applyQuoteToItem(Map<String, dynamic> item, Map<String, dynamic> q) {
    final price = (q['price'] as num? ?? 0.0).toDouble();
    if (price <= 0) {
      item['price'] = 0.0;
      item['chg'] = '--';
      item['signal'] = null;
      item['target'] = null;
      item['stop_loss'] = null;
      item['trailing_sl'] = null;
      item['is_high_beta'] = false;
      item['is_circuit_locked'] = false;
      item['circuit_lock_type'] = null;
      return;
    }

    final oldPrice = (item['price'] as num? ?? 0.0).toDouble();
    if (oldPrice > 0 && price > 0 && price != oldPrice) {
      item['tick_direction'] = price > oldPrice ? 'up' : 'down';
    }

    item['price'] = price;
    final num? chgVal = q['change_pct'] as num?;
    final isPos = chgVal != null ? (chgVal >= 0) : (q['is_positive'] == true);
    final chgPctStr = chgVal != null ? chgVal.toStringAsFixed(2) : '0.00';
    item['is_positive'] = isPos;
    item['chg'] = "${isPos ? '+' : ''}$chgPctStr%";
    if (q['name'] != null && q['name'].toString().isNotEmpty) {
      item['name'] = q['name'];
    }
    if (q['exchange'] != null && q['exchange'].toString().isNotEmpty) {
      item['exchange'] = q['exchange'];
    }

    // Zero-Default Policy: Filter out placeholder 'HOLD', 'MONITORING', etc.
    final rawSignal = q['signal']?.toString().trim();
    if (rawSignal != null && rawSignal.isNotEmpty && rawSignal != '--' && rawSignal != 'HOLD' && rawSignal != 'MONITORING') {
      item['signal'] = rawSignal;
    } else {
      item['signal'] = null;
    }

    final rawTarget = q['target']?.toString();
    if (rawTarget != null && rawTarget != '--' && rawTarget != '₹0' && rawTarget != '0' && rawTarget.isNotEmpty && item['signal'] != null) {
      if (rawTarget.contains('CUT') || rawTarget.contains('EXIT') || rawTarget.startsWith('₹')) {
        item['target'] = rawTarget;
      } else {
        item['target'] = "₹$rawTarget";
      }
    } else {
      item['target'] = null;
    }

    final rawSl = q['stop_loss']?.toString();
    if (rawSl != null && rawSl != '--' && rawSl != '₹0' && rawSl != '0' && rawSl.isNotEmpty && item['signal'] != null) {
      if (rawSl.contains('BREACHED') || rawSl.startsWith('₹')) {
        item['stop_loss'] = rawSl;
      } else {
        item['stop_loss'] = "₹$rawSl";
      }
    } else {
      item['stop_loss'] = null;
    }
    item['trailing_sl'] = item['signal'] != null ? q['trailing_sl'] : null;
    item['is_high_beta'] = q['is_high_beta'] == true;
    item['volatility_regime'] = q['volatility_regime'];
    item['is_circuit_locked'] = q['is_circuit_locked'] == true;
    item['circuit_lock_type'] = q['circuit_lock_type'];
    item['camarilla_levels'] = q['camarilla_levels'];
    item['camarilla_open_type'] = q['camarilla_open_type'];
    item['camarilla_cluster'] = q['camarilla_cluster'];
    item['candlestick_patterns'] = q['candlestick_patterns'];
    item['derivatives'] = q['derivatives'];
    item['sector_rs'] = q['sector_rs'];
    item['event_risk'] = q['event_risk'];
    item['liquidity_info'] = q['liquidity_info'];
    item['overnight_risk'] = q['overnight_risk'];
  }

  Future<bool> addStock(
    String symbol, {
    String? exchange,
    String? isin,
    String? companyName,
    bool isAutoSynced = false,
  }) async {
    final success = await SupabaseService().addToWatchlist(
      symbol,
      exchange: exchange,
      isin: isin,
      companyName: companyName,
      isAutoSynced: isAutoSynced,
    );
    if (success) {
      // Optimistic refresh
      await refreshQuotesOnly();
    }
    return success;
  }

  Future<bool> removeStock(dynamic id, [String? symbol]) async {
    final success = await SupabaseService().removeFromWatchlist(id, symbol);
    if (success) {
      _watchlist.removeWhere((item) => item['id'] == id || item['symbol'] == symbol);
      notifyListeners();
    }
    return success;
  }

  Future<void> toggleAutoSync(bool enabled) async {
    _autoSync = enabled;
    notifyListeners();
    await SupabaseService().updateProfile({'demat_auto_sync': enabled});
  }

  void _scheduleStreamReconnect() {
    _streamReconnectTimer?.cancel();
    if (_currentUserId == null || _watchlist.isEmpty) return;
    final delaySecs = (2 << _streamReconnectAttempts).clamp(2, 30).toInt();
    _streamReconnectAttempts = (_streamReconnectAttempts + 1).clamp(0, 4).toInt();
    _streamReconnectTimer = Timer(Duration(seconds: delaySecs), () {
      _activeStreamSymbolsKey = '';
      _startQuoteStream();
    });
  }

  void _startQuoteStream() {
    if (_currentUserId == null || _watchlist.isEmpty) {
      _quoteStreamSub?.cancel();
      _quoteStreamSub = null;
      _streamReconnectTimer?.cancel();
      _isStreamActive = false;
      _activeStreamSymbolsKey = '';
      return;
    }

    final symbols = _watchlist
        .map((item) => (item['symbol']?.toString() ?? '').trim().toUpperCase())
        .where((s) => s.isNotEmpty)
        .toSet()
        .toList()
      ..sort();

    if (symbols.isEmpty) return;

    final nextKey = symbols.join(',');
    if (_quoteStreamSub != null && _activeStreamSymbolsKey == nextKey) {
      return;
    }

    _quoteStreamSub?.cancel();
    _quoteStreamSub = null;
    _streamReconnectTimer?.cancel();
    _isStreamActive = false;
    _activeStreamSymbolsKey = nextKey;

    try {
      _quoteStreamSub = ApiService().streamStockQuotes(symbols).listen(
        (tick) {
          _isStreamActive = true;
          _streamReconnectAttempts = 0;
          _applyStreamTick(tick);
        },
        onError: (e) {
          _isStreamActive = false;
          _scheduleStreamReconnect();
        },
        onDone: () {
          _isStreamActive = false;
          _scheduleStreamReconnect();
        },
        cancelOnError: false,
      );
    } catch (_) {
      _isStreamActive = false;
      _scheduleStreamReconnect();
    }
  }

  void _applyStreamTick(Map<String, dynamic> tick) {
    final sym = (tick['symbol']?.toString() ?? '').toUpperCase();
    if (sym.isEmpty) return;
    final cleanSym = sym.replaceAll(RegExp(r'\.(BO|NS)$'), '');
    _pendingTicks[cleanSym] = tick;
    _coalesceTimer ??= Timer(const Duration(milliseconds: 150), _flushPendingTicks);
  }

  void _flushPendingTicks() {
    _coalesceTimer = null;
    if (_pendingTicks.isEmpty) return;
    final batch = Map<String, Map<String, dynamic>>.from(_pendingTicks);
    _pendingTicks.clear();

    bool modified = false;
    for (final item in _watchlist) {
      final itemSym = (item['symbol']?.toString() ?? '').toUpperCase();
      final itemClean = itemSym.replaceAll(RegExp(r'\.(BO|NS)$'), '');
      final tick = batch[itemClean] ?? batch[itemSym];
      if (tick == null) continue;

      final newPrice = (tick['price'] as num? ?? 0.0).toDouble();
      final oldPrice = (item['price'] as num? ?? 0.0).toDouble();

      if (oldPrice > 0 && newPrice > 0 && oldPrice != newPrice) {
        item['tick_direction'] = newPrice > oldPrice ? 'up' : 'down';
        _flashTimers[itemClean]?.cancel();
        _flashTimers[itemClean] = Timer(const Duration(milliseconds: 800), () {
          item.remove('tick_direction');
          notifyListeners();
        });
      }

      _applyQuoteToItem(item, tick);
      modified = true;
    }

    if (modified) {
      notifyListeners();
    }
  }

  @override
  void dispose() {
    _watchlistSub?.cancel();
    _refreshTimer?.cancel();
    _quoteStreamSub?.cancel();
    _streamReconnectTimer?.cancel();
    _coalesceTimer?.cancel();
    _pendingTicks.clear();
    for (final t in _flashTimers.values) {
      t.cancel();
    }
    _flashTimers.clear();
    super.dispose();
  }
}
