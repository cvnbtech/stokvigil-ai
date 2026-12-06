import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import '../models/models.dart';
import 'supabase_service.dart';

class ApiService {
  // Persistent keep-alive HTTP client to reuse TLS sockets across all REST requests
  static final http.Client _httpClient = http.Client();

  // Static L1 In-Memory Cache for 0ms SWR (Stale-While-Revalidate) screen rendering
  static final Map<String, Map<String, dynamic>> _quotesCache = {};
  static final Map<String, DateTime> _quotesCacheTimestamps = {};
  static final StreamController<Map<String, dynamic>> _liveTickController =
      StreamController<Map<String, dynamic>>.broadcast();

  static Stream<Map<String, dynamic>> get liveTickStream => _liveTickController.stream;

  static Map<String, dynamic>? getCachedQuote(String symbol) {
    final clean = symbol.trim().toUpperCase().replaceAll(RegExp(r'\.(BO|NS)$'), '');
    return _quotesCache[clean] ?? _quotesCache[symbol.trim().toUpperCase()];
  }

  static Map<String, Map<String, dynamic>> getAllCachedQuotes() {
    return Map.unmodifiable(_quotesCache);
  }

  static void setCachedQuote(String symbol, Map<String, dynamic> quote) {
    final clean = symbol.trim().toUpperCase().replaceAll(RegExp(r'\.(BO|NS)$'), '');
    _quotesCache[clean] = quote;
    _quotesCache[symbol.trim().toUpperCase()] = quote;
    _quotesCacheTimestamps[clean] = DateTime.now();
  }

  static String get baseUrl {
    const configured = String.fromEnvironment(
      'BACKEND_URL',
      defaultValue: String.fromEnvironment(
        'STOKVIGIL_BACKEND_URL',
        defaultValue: '',
      ),
    );
    if (configured.isNotEmpty && !configured.contains('xxxx.a.run.app')) {
      return configured.replaceAll(RegExp(r'/+$'), '');
    }
    // In local development/debug if no explicit backend is configured:
    // Route Android emulator to host machine port 8000; default to localhost for desktop/web.
    if (kDebugMode) {
      if (defaultTargetPlatform == TargetPlatform.android) {
        return 'http://10.0.2.2:8000';
      }
      return 'http://localhost:8000';
    }
    return '';
  }

  Map<String, String> _getAuthHeaders() {
    String? token;
    try {
      if (SupabaseService.isConfigured) {
        token = SupabaseService().client.auth.currentSession?.accessToken;
      }
    } catch (_) {
      token = null;
    }
    return {
      'Content-Type': 'application/json',
      if (token != null && token.isNotEmpty) 'Authorization': 'Bearer $token',
    };
  }

  Future<bool> saveIciciCredentials({
    required String userId,
    required String sessionToken,
    String broker = 'icici',
    String? clientId,
    String? apiKey,
  }) async {
    try {
      final res = await _httpClient.post(
        Uri.parse('$baseUrl/api/user/credentials'),
        headers: _getAuthHeaders(),
        body: jsonEncode({
          'user_id': userId,
          'session_token': sessionToken,
          'broker': broker,
          if (clientId != null && clientId.trim().isNotEmpty) 'client_id': clientId.trim(),
          if (apiKey != null && apiKey.trim().isNotEmpty) 'api_key': apiKey.trim(),
        }),
      ).timeout(const Duration(seconds: 30));
      return res.statusCode == 200;
    } catch (e) {
      debugPrint("API Error saving credentials: $e");
      return false;
    }
  }

  Future<String?> fetchBrokerLoginUrl([String broker = 'icici']) async {
    try {
      final res = await _httpClient
          .get(
            Uri.parse('$baseUrl/api/broker/$broker/login-url'),
            headers: _getAuthHeaders(),
          )
          .timeout(const Duration(seconds: 15));
      if (res.statusCode == 200) {
        final data = jsonDecode(res.body);
        return data['login_url']?.toString();
      }
    } catch (e) {
      debugPrint("API Error fetching broker login URL: $e");
    }
    return null;
  }

  Future<List<Map<String, dynamic>>> fetchSupportedBrokers() async {
    try {
      final res = await _httpClient
          .get(
            Uri.parse('$baseUrl/api/brokers'),
            headers: _getAuthHeaders(),
          )
          .timeout(const Duration(seconds: 15));
      if (res.statusCode == 200) {
        final data = jsonDecode(res.body);
        if (data['brokers'] is List) {
          return List<Map<String, dynamic>>.from(data['brokers']);
        }
      }
    } catch (e) {
      debugPrint("API Error fetching brokers: $e");
    }
    return [];
  }

  Future<Map<String, dynamic>?> fetchUserCredentials(String userId) async {
    try {
      final res = await _httpClient
          .get(
            Uri.parse('$baseUrl/api/user/credentials?user_id=$userId'),
            headers: _getAuthHeaders(),
          )
          .timeout(const Duration(seconds: 30));
      if (res.statusCode == 200) {
        return jsonDecode(res.body);
      }
    } catch (e) {
      debugPrint("API Error fetching user credentials: $e");
    }
    return null;
  }

  Future<List<Map<String, dynamic>>> searchStocks(String query) async {
    if (query.trim().isEmpty) return [];
    try {
      final q = Uri.encodeComponent(query.trim());
      final res = await _httpClient
          .get(Uri.parse('$baseUrl/api/stocks/search?q=$q'))
          .timeout(const Duration(seconds: 4));
      if (res.statusCode == 200) {
        final data = jsonDecode(res.body);
        final list = (data['stocks'] as List?)?.map((e) => Map<String, dynamic>.from(e)).toList() ?? [];
        if (list.isNotEmpty) return list;
      }
    } catch (e) {
      debugPrint("API backend search fallback: $e");
    }
    return _searchDirectYahoo(query.trim());
  }

  Future<Map<String, dynamic>> validateStock(String symbol) async {
    final sym = symbol.trim().toUpperCase();
    if (sym.length < 2) {
      return {"is_valid": false, "symbol": sym, "error": "Symbol too short."};
    }
    try {
      final q = Uri.encodeComponent(sym);
      final res = await _httpClient
          .get(Uri.parse('$baseUrl/api/stocks/validate?symbol=$q'))
          .timeout(const Duration(seconds: 4));
      if (res.statusCode == 200) {
        return jsonDecode(res.body);
      }
    } on TimeoutException {
      debugPrint("API Timeout validating stock '$sym'");
    } catch (e) {
      debugPrint("API Error validating stock: $e");
    }
    return _validateDirectYahoo(sym);
  }

  Future<Map<String, dynamic>> fetchBatchQuotes(List<String> symbols) async {
    if (symbols.isEmpty) return {};
    final clean = symbols.map((s) => s.trim().toUpperCase()).where((s) => s.isNotEmpty).toSet().toList();
    if (clean.isEmpty) return {};

    final quotes = <String, dynamic>{};
    final missing = <String>[];

    // Check L1 In-Memory SWR Cache first
    for (final sym in clean) {
      final cached = getCachedQuote(sym);
      if (cached != null && (cached['price'] as num? ?? 0) > 0) {
        quotes[sym] = cached;
      }
    }

    // Tier 1: Fetch from backend ONLY if backend URL is configured in the environment
    if (baseUrl.isNotEmpty) {
      try {
        final q = Uri.encodeComponent(clean.join(','));
        final res = await _httpClient
            .get(Uri.parse('$baseUrl/api/stocks/quotes?symbols=$q'))
            .timeout(const Duration(milliseconds: 2500));
        if (res.statusCode == 200) {
          final data = jsonDecode(res.body);
          final bQuotes = Map<String, dynamic>.from(data['quotes'] ?? {});
          for (final sym in clean) {
            if (bQuotes.containsKey(sym) && bQuotes[sym] is Map && (bQuotes[sym]['price'] as num? ?? 0) > 0) {
              final qData = Map<String, dynamic>.from(bQuotes[sym]);
              quotes[sym] = qData;
              setCachedQuote(sym, qData);
            } else if (!quotes.containsKey(sym)) {
              missing.add(sym);
            }
          }
        } else {
          for (final sym in clean) {
            if (!quotes.containsKey(sym)) missing.add(sym);
          }
        }
      } catch (e) {
        debugPrint("API backend quotes fetch skipped/failed ($e), falling back directly");
        for (final sym in clean) {
          if (!quotes.containsKey(sym)) missing.add(sym);
        }
      }
    } else {
      // Pure environment-driven: No backend URL configured, 0ms latency straight to Tier 2
      for (final sym in clean) {
        if (!quotes.containsKey(sym)) missing.add(sym);
      }
    }

    // Tier 2: Direct Yahoo Finance fallback for any still-missing symbols
    if (missing.isNotEmpty) {
      await Future.wait(missing.map((sym) async {
        final directQuote = await _fetchDirectYahooQuote(sym);
        if (directQuote != null) {
          quotes[sym] = directQuote;
          setCachedQuote(sym, directQuote);
        }
      }));
    }

    return quotes;
  }

  /// Institutional Sub-Millisecond WebSocket Live Tick Stream (< 20ms latency)
  /// with seamless transparent fallback to HTTP SSE /api/stocks/stream.
  Stream<Map<String, dynamic>> streamStockQuotes(List<String> symbols) async* {
    if (baseUrl.isEmpty || symbols.isEmpty) return;
    final clean = symbols
        .map((s) => s.trim().toUpperCase())
        .where((s) => s.isNotEmpty)
        .toSet()
        .toList();
    if (clean.isEmpty) return;

    // 1. Attempt native WebSocket /ws/quotes on non-web platforms
    if (!kIsWeb) {
      WebSocket? ws;
      Timer? pingTimer;
      try {
        final wsUrl = baseUrl
            .replaceFirst(RegExp(r'^https://'), 'wss://')
            .replaceFirst(RegExp(r'^http://'), 'ws://')
            .replaceAll(RegExp(r'/+$'), '');
        ws = await WebSocket.connect('$wsUrl/ws/quotes').timeout(const Duration(seconds: 5));
        ws.add(jsonEncode({'action': 'subscribe', 'symbols': clean}));
        pingTimer = Timer.periodic(const Duration(seconds: 25), (_) {
          if (ws?.readyState == WebSocket.open) {
            try {
              ws!.add(jsonEncode({'action': 'ping'}));
            } catch (_) {}
          }
        });

        await for (final raw in ws) {
          if (raw is! String) continue;
          try {
            final msg = jsonDecode(raw);
            if (msg is Map && msg['event'] == 'tick' && msg['data'] is Map) {
              final map = Map<String, dynamic>.from(msg['data'] as Map);
              final sym = map['symbol']?.toString() ?? '';
              if (sym.isNotEmpty && (map['price'] as num? ?? 0) > 0) {
                setCachedQuote(sym, map);
              }
              _liveTickController.add(map);
              yield map;
            }
          } catch (_) {}
        }
        return;
      } catch (e) {
        debugPrint("WS /ws/quotes fallback to SSE: $e");
      } finally {
        pingTimer?.cancel();
        try {
          await ws?.close();
        } catch (_) {}
      }
    }

    // 2. Fallback: HTTP SSE /api/stocks/stream
    yield* _streamStockQuotesSse(clean);
  }

  Stream<Map<String, dynamic>> _streamStockQuotesSse(List<String> clean) async* {
    final uri = Uri.parse('$baseUrl/api/stocks/stream?symbols=${Uri.encodeComponent(clean.join(','))}');
    final request = http.Request('GET', uri)
      ..headers['Accept'] = 'text/event-stream'
      ..headers['Cache-Control'] = 'no-cache';

    final client = http.Client();
    try {
      final response = await client.send(request);
      if (response.statusCode != 200) {
        client.close();
        return;
      }

      String buffer = '';
      await for (final chunk in response.stream.transform(utf8.decoder)) {
        buffer += chunk.replaceAll('\r\n', '\n');
        final lines = buffer.split('\n\n');
        buffer = lines.removeLast();

        for (final block in lines) {
          final trimmed = block.trim();
          if (trimmed.isEmpty || trimmed.startsWith(':')) continue;

          if (trimmed.startsWith('event: snapshot')) {
            final dataIdx = trimmed.indexOf('data:');
            if (dataIdx != -1) {
              final jsonStr = trimmed.substring(dataIdx + 5).trim();
              try {
                final list = jsonDecode(jsonStr);
                if (list is List) {
                  for (final item in list) {
                    if (item is Map) {
                      final map = Map<String, dynamic>.from(item);
                      final sym = map['symbol']?.toString() ?? '';
                      if (sym.isNotEmpty && (map['price'] as num? ?? 0) > 0) {
                        setCachedQuote(sym, map);
                      }
                      _liveTickController.add(map);
                      yield map;
                    }
                  }
                }
              } catch (_) {}
            }
          } else if (trimmed.startsWith('event: tick') || trimmed.contains('data:')) {
            final dataIdx = trimmed.indexOf('data:');
            if (dataIdx != -1) {
              final jsonStr = trimmed.substring(dataIdx + 5).trim();
              try {
                final rawMap = jsonDecode(jsonStr);
                if (rawMap is Map) {
                  final map = Map<String, dynamic>.from(rawMap);
                  final sym = map['symbol']?.toString() ?? '';
                  if (sym.isNotEmpty && (map['price'] as num? ?? 0) > 0) {
                    setCachedQuote(sym, map);
                  }
                  _liveTickController.add(map);
                  yield map;
                }
              } catch (_) {}
            }
          }
        }
      }
    } catch (e) {
      debugPrint("SSE Stream connection ended/note: $e");
    } finally {
      client.close();
    }
  }

  Future<Map<String, dynamic>?> _fetchDirectYahooQuote(String sym) async {
    final headers = {
      'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
      'Referer': 'https://finance.yahoo.com/',
      'Accept': 'application/json, text/plain, */*',
    };

    final cleanSym = sym.replaceAll(RegExp(r'\.(BO|NS)$'), '').trim();

    for (final suffix in ['.NS', '.BO']) {
      final exch = suffix == '.NS' ? 'NSE' : 'BSE';
      for (final host in ['query1.finance.yahoo.com', 'query2.finance.yahoo.com']) {
        try {
          final url = Uri.parse('https://$host/v8/finance/chart/${Uri.encodeComponent(cleanSym)}$suffix?range=5d&interval=1d');
          final res = await _httpClient.get(url, headers: headers).timeout(const Duration(milliseconds: 2500));
          if (res.statusCode == 200) {
            final data = jsonDecode(res.body);
            final resList = data['chart']?['result'] as List?;
            if (resList != null && resList.isNotEmpty) {
              final meta = resList[0]['meta'] as Map<String, dynamic>?;
              final p = meta?['regularMarketPrice'];
              if (p != null && (p as num) > 0) {
                final price = (p as num).toDouble();
                final prev = (meta?['chartPreviousClose'] ?? meta?['previousClose'] ?? price) as num;
                final chgPct = prev > 0 ? (((price - prev.toDouble()) / prev.toDouble()) * 100) : 0.0;
                final name = (meta?['shortName'] ?? meta?['longName'] ?? '$cleanSym ($exch)').toString();
                final dayHigh = meta?['regularMarketDayHigh'] != null ? (meta!['regularMarketDayHigh'] as num).toDouble() : null;
                final dayLow = meta?['regularMarketDayLow'] != null ? (meta!['regularMarketDayLow'] as num).toDouble() : null;

                // Extract completed prior-day (D-1) bar to guarantee static horizontal Camarilla pivots
                final quoteObj = resList[0]['indicators']?['quote']?[0] as Map<String, dynamic>?;
                final rawHighs = (quoteObj?['high'] as List?)?.whereType<num>().toList() ?? [];
                final rawLows = (quoteObj?['low'] as List?)?.whereType<num>().toList() ?? [];
                final rawCloses = (quoteObj?['close'] as List?)?.whereType<num>().toList() ?? [];

                double? hPrev;
                double? lPrev;
                double cPrev = prev.toDouble();

                if (rawHighs.length >= 2 && rawLows.length >= 2) {
                  hPrev = rawHighs[rawHighs.length - 2].toDouble();
                  lPrev = rawLows[rawLows.length - 2].toDouble();
                  if (rawCloses.length >= 2) {
                    cPrev = rawCloses[rawCloses.length - 2].toDouble();
                  }
                } else if (rawHighs.length == 1 && rawLows.length == 1) {
                  hPrev = rawHighs[0].toDouble();
                  lPrev = rawLows[0].toDouble();
                }

                // Calculate authentic Camarilla Equation Pivots anchored strictly to D-1 completed session
                final double refHigh = hPrev ?? (dayHigh ?? price);
                final double refLow = lPrev ?? (dayLow ?? price);
                final double trueRange = math.max(refHigh - refLow, math.max((refHigh - cPrev).abs(), (refLow - cPrev).abs()));
                final bool hasRealVol = trueRange > 0 && cPrev > 0 && price > 0;

                // Intraday Expansion Ratio (IER) & High-Beta Event Buffering
                final double intradayRange = (dayHigh != null && dayLow != null) ? math.max(0.0, dayHigh - dayLow) : 0.0;
                final double ier = trueRange > 0 ? (intradayRange / trueRange) : 0.0;
                final bool isHighBeta = ier >= 1.25;
                final double bufferMult = isHighBeta ? 0.25 : 0.10;
                final double atrBuffer = trueRange * bufferMult;

                final double h3 = cPrev + (trueRange * 1.1 / 4.0);
                final double h4 = cPrev + (trueRange * 1.1 / 2.0);
                final double l3 = cPrev - (trueRange * 1.1 / 4.0);
                final double l4 = cPrev - (trueRange * 1.1 / 2.0);

                final double bufferedH4 = h4 + atrBuffer;
                final double bufferedL4 = l4 - atrBuffer;

                String? targetStr;
                String? slStr;
                String? signalStr;
                String? signalTypeStr;

                if (hasRealVol && price > 0) {
                  if (price >= bufferedH4) {
                    signalStr = 'STRONG BUY';
                    signalTypeStr = 'strong_buy';
                    targetStr = '₹${(h4 + (trueRange * 0.5)).toStringAsFixed(2)}';
                    slStr = '₹${h3.toStringAsFixed(2)}';
                  } else if (price >= h3) {
                    signalStr = 'BUY';
                    signalTypeStr = 'buy';
                    targetStr = '₹${h4.toStringAsFixed(2)}';
                    slStr = '₹${l3.toStringAsFixed(2)}';
                  } else if (price <= bufferedL4 || price <= l4) {
                    signalStr = 'STOP LOSS EXIT';
                    signalTypeStr = 'danger';
                    targetStr = 'CUT RISK';
                    slStr = '₹${l4.toStringAsFixed(2)} BREACHED';
                  } else if (price <= l3) {
                    signalStr = 'SELL';
                    signalTypeStr = 'sell';
                    targetStr = '₹${l4.toStringAsFixed(2)}';
                    slStr = '₹${h3.toStringAsFixed(2)}';
                  }
                  // Zero-Default Policy: If price trades between L3 and H3 (neutral consolidation),
                  // do NOT invent fake signals ('HOLD', 'MONITORING', 'ACCUMULATE') or dummy targets/stops.
                  // signalStr, signalTypeStr, targetStr, slStr remain null (rendered as '--' on client UI).
                }

                // Dynamic Chandelier Trailing Stop (2.0x ATR for High Beta, 1.5x ATR for Standard)
                // Calculated strictly when real volume exists and an active trade setup is triggered
                final double trailMult = isHighBeta ? 2.0 : 1.5;
                final double peakVal = math.max(price, dayHigh ?? price);
                final double rawTrailSl = math.max(l3, peakVal - (trailMult * trueRange));
                final String? trailingSlStr = (hasRealVol && price > 0 && signalStr != null)
                    ? '₹${rawTrailSl.toStringAsFixed(2)}'
                    : null;

                return {
                  'symbol': cleanSym,
                  'name': name,
                  'exchange': exch,
                  'price': double.parse(price.toStringAsFixed(2)),
                  'change_pct': double.parse(chgPct.toStringAsFixed(2)),
                  'is_positive': chgPct >= 0,
                  'day_high': dayHigh != null ? double.parse(dayHigh.toStringAsFixed(2)) : null,
                  'day_low': dayLow != null ? double.parse(dayLow.toStringAsFixed(2)) : null,
                  'target': targetStr,
                  'stop_loss': slStr,
                  'trailing_sl': trailingSlStr,
                  'is_high_beta': isHighBeta,
                  'volatility_regime': isHighBeta ? 'HIGH_BETA_EVENT' : 'STANDARD_CAMARILLA',
                  'signal': signalStr,
                  'signal_type': signalTypeStr,
                  'disclaimer': 'Authentic mathematical Camarilla Equation pivots (H3/H4/L3/L4) from live market volatility.',
                };
              }
            }
          }
        } catch (_) {
          // Try next host/suffix
        }
      }
    }
    return null;
  }

  Future<List<Map<String, dynamic>>> _searchDirectYahoo(String query) async {
    final searchHeaders = {
      'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
      'Accept': 'application/json, text/plain, */*',
    };

    for (final host in ['query1.finance.yahoo.com', 'query2.finance.yahoo.com']) {
      try {
        final url = Uri.parse('https://$host/v1/finance/search?q=${Uri.encodeComponent(query)}&quotesCount=10&newsCount=0');
        final res = await _httpClient.get(url, headers: searchHeaders).timeout(const Duration(seconds: 5));
        if (res.statusCode == 200) {
          final data = jsonDecode(res.body);
          final rawQuotes = (data['quotes'] as List?) ?? [];
          final results = <Map<String, dynamic>>[];
          final seen = <String>{};

          for (final item in rawQuotes) {
            final sym = (item['symbol'] ?? '').toString();
            final quoteType = (item['quoteType'] ?? '').toString();
            if (quoteType != 'EQUITY') continue;

            String cleanSym = sym;
            String exchange = 'NSE';
            if (sym.endsWith('.NS')) {
              cleanSym = sym.substring(0, sym.length - 3);
              exchange = 'NSE';
            } else if (sym.endsWith('.BO')) {
              cleanSym = sym.substring(0, sym.length - 3);
              exchange = 'BSE';
            } else if (['NSI', 'NSE'].contains(item['exchange'])) {
              exchange = 'NSE';
            } else if (['BOM', 'BSE'].contains(item['exchange'])) {
              exchange = 'BSE';
            } else {
              continue;
            }

            if (seen.contains(cleanSym) || cleanSym.startsWith('0P')) continue;
            seen.add(cleanSym);

            final name = (item['longname'] ?? item['shortname'] ?? cleanSym).toString();
            final sector = (item['sector'] ?? item['industry'] ?? '$exchange Listed').toString();

            results.add({
              'symbol': cleanSym,
              'name': name,
              'exchange': exchange,
              'full_symbol': sym,
              'sector': sector,
            });

            if (results.length >= 8) break;
          }

          if (results.isNotEmpty) return results;
        }
      } catch (_) {}
    }
    return [];
  }

  Future<Map<String, dynamic>> _validateDirectYahoo(String sym) async {
    final quote = await _fetchDirectYahooQuote(sym);
    if (quote != null && quote['price'] != null && (quote['price'] as num) > 0) {
      return {
        'is_valid': true,
        'symbol': sym,
        'name': quote['name'],
        'exchange': quote['exchange'],
        'price': quote['price'],
        'full_symbol': '${quote['symbol']}.${quote['exchange'] == 'NSE' ? 'NS' : 'BO'}',
      };
    }
    return {
      'is_valid': false,
      'symbol': sym,
      'error': "Could not verify '$sym' on NSE/BSE. Please select from search suggestions.",
    };
  }

  Future<bool> deleteUserAccount(String userId) async {
    try {
      final res = await _httpClient.post(
        Uri.parse('$baseUrl/api/user/delete-account'),
        headers: _getAuthHeaders(),
        body: jsonEncode({'user_id': userId}),
      ).timeout(const Duration(seconds: 30));
      return res.statusCode == 200;
    } catch (e) {
      debugPrint("API Error deleting account: $e");
      return false;
    }
  }

  Future<Map<String, dynamic>> fetchPortfolioSummary(String userId) async {
    try {
      final res = await _httpClient
          .get(
            Uri.parse('$baseUrl/api/user/portfolio?user_id=$userId'),
            headers: _getAuthHeaders(),
          )
          .timeout(const Duration(seconds: 30));
      if (res.statusCode == 200) {
        return jsonDecode(res.body);
      }
    } catch (e) {
      debugPrint("API Error fetching portfolio: $e");
    }

    // Check credentials directly via Supabase if backend is unreachable
    final creds = await SupabaseService().checkCredentials();
    return {
      "has_credentials": creds != null,
      "token_date": creds?['token_date'],
      "total_portfolio_value": 0.0,
      "total_investment_value": 0.0,
      "total_pnl": 0.0,
      "total_pnl_percent": 0.0,
      "holdings": []
    };
  }

  Future<List<StokAlert>> fetchAlerts(String userId) async {
    try {
      final res = await _httpClient
          .get(
            Uri.parse('$baseUrl/api/user/alerts?user_id=$userId'),
            headers: _getAuthHeaders(),
          )
          .timeout(const Duration(seconds: 30));
      if (res.statusCode == 200) {
        final data = jsonDecode(res.body);
        final list = (data['alerts'] as List? ?? []);
        if (list.isNotEmpty) {
          return list.map((item) => StokAlert.fromJson(item)).toList();
        }
      }
    } catch (e) {
      debugPrint("API Error fetching alerts from backend: $e");
    }

    // Direct Supabase query fallback (Live PostgreSQL RLS)
    return await SupabaseService().fetchAlerts();
  }

  Future<bool> registerDeviceToken({
    required String userId,
    String? fcmToken,
    bool? fcmEnabled,
    String? telegramChatId,
    bool? telegramEnabled,
    String? alertSensitivity,
    String? executionMode,
    double? maxDailyLossInr,
    double? maxPortfolioHeatPct,
    double? tradingCapitalInr,
  }) async {
    // Update direct Supabase profile table first for instant reliability
    final profileUpdates = <String, dynamic>{};
    if (fcmToken != null) profileUpdates['fcm_device_token'] = fcmToken;
    if (fcmEnabled != null) profileUpdates['fcm_enabled'] = fcmEnabled;
    if (telegramChatId != null) profileUpdates['telegram_chat_id'] = telegramChatId;
    if (telegramEnabled != null) profileUpdates['telegram_enabled'] = telegramEnabled;
    if (alertSensitivity != null) profileUpdates['alert_sensitivity'] = alertSensitivity;
    if (executionMode != null) profileUpdates['execution_mode'] = executionMode;
    if (maxDailyLossInr != null) profileUpdates['max_daily_loss_inr'] = maxDailyLossInr;
    if (maxPortfolioHeatPct != null) profileUpdates['max_portfolio_heat_pct'] = maxPortfolioHeatPct;
    if (tradingCapitalInr != null) profileUpdates['trading_capital_inr'] = tradingCapitalInr;
    
    if (profileUpdates.isNotEmpty) {
      await SupabaseService().updateProfile(profileUpdates);
    }

    try {
      final res = await _httpClient.post(
        Uri.parse('$baseUrl/api/auth/register-device'),
        headers: _getAuthHeaders(),
        body: jsonEncode({
          'user_id': userId,
          if (fcmToken != null) 'fcm_device_token': fcmToken,
          if (fcmEnabled != null) 'fcm_enabled': fcmEnabled,
          if (telegramChatId != null) 'telegram_chat_id': telegramChatId,
          if (telegramEnabled != null) 'telegram_enabled': telegramEnabled,
          if (alertSensitivity != null) 'alert_sensitivity': alertSensitivity,
          if (executionMode != null) 'execution_mode': executionMode,
          if (maxDailyLossInr != null) 'max_daily_loss_inr': maxDailyLossInr,
          if (maxPortfolioHeatPct != null) 'max_portfolio_heat_pct': maxPortfolioHeatPct,
          if (tradingCapitalInr != null) 'trading_capital_inr': tradingCapitalInr,
        }),
      ).timeout(const Duration(seconds: 30));
      return res.statusCode == 200;
    } catch (e) {
      debugPrint("API Error registering device token via HTTP: $e");
      return profileUpdates.isNotEmpty;
    }
  }

  Future<Map<String, dynamic>?> fetchFiiDiiFlows() async {
    try {
      final res = await _httpClient
          .get(Uri.parse('$baseUrl/api/market/fii-dii-flows'))
          .timeout(const Duration(seconds: 15));
      if (res.statusCode == 200) {
        return jsonDecode(res.body);
      }
    } catch (e) {
      debugPrint("API Error fetching FII/DII flows: $e");
    }
    return null;
  }

  Future<Map<String, dynamic>?> fetchStockCandles({
    required String symbol,
    String interval = "5m",
    String period = "5d",
  }) async {
    final cleanSym = symbol.trim().toUpperCase();
    if (cleanSym.isEmpty) return null;
    try {
      final q = Uri.encodeComponent(cleanSym);
      final res = await _httpClient
          .get(
            Uri.parse('$baseUrl/api/stocks/candles?symbol=$q&interval=$interval&period=$period'),
            headers: _getAuthHeaders(),
          )
          .timeout(const Duration(seconds: 35));
      if (res.statusCode == 200) {
        return jsonDecode(res.body);
      } else {
        debugPrint("API Error fetching candles for $cleanSym (HTTP ${res.statusCode}): ${res.body}");
      }
    } catch (e) {
      debugPrint("API Error fetching stock candles for $cleanSym: $e");
    }
    return null;
  }

  Future<Map<String, dynamic>?> fetchAccuracyLedger() async {
    try {
      final res = await _httpClient
          .get(
            Uri.parse('$baseUrl/api/market/accuracy-ledger'),
            headers: _getAuthHeaders(),
          )
          .timeout(const Duration(seconds: 20));
      if (res.statusCode == 200) {
        return jsonDecode(res.body);
      } else {
        debugPrint("API Error fetching accuracy ledger (HTTP ${res.statusCode}): ${res.body}");
      }
    } catch (e) {
      debugPrint("API Error fetching accuracy ledger: $e");
    }
    return null;
  }

  Future<Map<String, dynamic>> placeTradeOrder({
    required String userId,
    required String symbol,
    required String action,
    required String orderType,
    required int quantity,
    required double price,
    double? triggerPrice,
    double? targetPrice,
    double? stopLossPrice,
    bool createOcoBracket = false,
    bool isPaper = false,
    bool autoTrailSl = false,
    String? idempotencyKey,
  }) async {
    final cleanSym = symbol.trim().toUpperCase();
    final key = idempotencyKey ?? '$userId-$cleanSym-${DateTime.now().millisecondsSinceEpoch}';
    try {
      final headers = _getAuthHeaders();
      headers['X-Idempotency-Key'] = key;

      final res = await _httpClient.post(
        Uri.parse('$baseUrl/api/v1/orders/place'),
        headers: headers,
        body: jsonEncode({
          'user_id': userId,
          'symbol': cleanSym,
          'action': action.toUpperCase(),
          'order_type': orderType.toUpperCase(),
          'quantity': quantity,
          'price': price,
          if (triggerPrice != null && triggerPrice > 0) 'trigger_price': triggerPrice,
          if (targetPrice != null && targetPrice > 0) 'target_price': targetPrice,
          if (stopLossPrice != null && stopLossPrice > 0) 'stop_loss_price': stopLossPrice,
          'create_oco_bracket': createOcoBracket,
          'is_paper': isPaper,
          'auto_trail_sl': autoTrailSl,
          'idempotency_key': key,
        }),
      ).timeout(const Duration(seconds: 25));

      if (res.statusCode == 200) {
        return {'success': true, 'data': jsonDecode(res.body)};
      } else {
        String msg = 'Execution error';
        try {
          final errBody = jsonDecode(res.body);
          msg = errBody['detail'] ?? errBody['message'] ?? 'HTTP ${res.statusCode}';
        } catch (_) {
          msg = 'HTTP ${res.statusCode}';
        }
        return {'success': false, 'error': msg};
      }
    } catch (e) {
      debugPrint("API Error placing trade order for $cleanSym: $e");
      return {'success': false, 'error': e.toString()};
    }
  }

  Future<Map<String, dynamic>?> fetchOrdersLedger(String userId) async {
    try {
      final res = await _httpClient
          .get(
            Uri.parse('$baseUrl/api/v1/orders?user_id=$userId'),
            headers: _getAuthHeaders(),
          )
          .timeout(const Duration(seconds: 15));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      }
    } catch (e) {
      debugPrint("API Error fetching orders ledger: $e");
    }
    return null;
  }

  Future<List<Map<String, dynamic>>> fetchOrders(String userId) async {
    final data = await fetchOrdersLedger(userId);
    if (data != null && data['orders'] is List) {
      return List<Map<String, dynamic>>.from(data['orders'] as List);
    }
    return [];
  }

  /// Previews NSE SPAN + Exposure margin & capital utilization before basket execution.
  Future<Map<String, dynamic>?> previewBasketMargin({
    required String brokerId,
    required String userId,
    required bool isPaper,
    required List<Map<String, dynamic>> legs,
  }) async {
    try {
      final res = await _httpClient
          .post(
            Uri.parse('$baseUrl/api/brokers/${Uri.encodeComponent(brokerId)}/margin-preview'),
            headers: _getAuthHeaders(),
            body: jsonEncode({
              'user_id': userId,
              'is_paper': isPaper,
              'legs': legs,
            }),
          )
          .timeout(const Duration(seconds: 15));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      }
    } catch (e) {
      debugPrint("API Error previewing basket margin: $e");
    }
    return null;
  }

  Future<bool> modifyOrder({
    required String userId,
    required String orderId,
    required double price,
    double? triggerPrice,
  }) async {
    try {
      final res = await _httpClient.post(
        Uri.parse('$baseUrl/api/v1/orders/$orderId/modify'),
        headers: _getAuthHeaders(),
        body: jsonEncode({
          'user_id': userId,
          'price': price,
          if (triggerPrice != null && triggerPrice > 0) 'trigger_price': triggerPrice,
        }),
      ).timeout(const Duration(seconds: 15));
      return res.statusCode == 200;
    } catch (e) {
      debugPrint("API Error modifying order $orderId: $e");
      return false;
    }
  }

  Future<bool> cancelOrder({
    required String userId,
    required String orderId,
  }) async {
    try {
      final res = await _httpClient.post(
        Uri.parse('$baseUrl/api/v1/orders/$orderId/cancel'),
        headers: _getAuthHeaders(),
        body: jsonEncode({'user_id': userId}),
      ).timeout(const Duration(seconds: 15));
      return res.statusCode == 200;
    } catch (e) {
      debugPrint("API Error canceling order $orderId: $e");
      return false;
    }
  }

  Future<Map<String, dynamic>?> fetchPaperPortfolio(String userId) async {
    try {
      final res = await _httpClient
          .get(
            Uri.parse('$baseUrl/api/v1/paper/portfolio?user_id=$userId'),
            headers: _getAuthHeaders(),
          )
          .timeout(const Duration(seconds: 15));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      }
    } catch (e) {
      debugPrint("API Error fetching paper portfolio: $e");
    }
    return null;
  }

  Future<bool> resetPaperPortfolio(String userId) async {
    try {
      final res = await _httpClient.post(
        Uri.parse('$baseUrl/api/v1/paper/reset'),
        headers: _getAuthHeaders(),
        body: jsonEncode({'user_id': userId}),
      ).timeout(const Duration(seconds: 15));
      return res.statusCode == 200;
    } catch (e) {
      debugPrint("API Error resetting paper portfolio: $e");
      return false;
    }
  }

  Future<Map<String, dynamic>?> runPortfolioBacktest({
    required List<String> symbols,
    String period = '1y',
    String interval = '1d',
    String strategy = 'camarilla_breakout',
    double capital = 500000.0,
    int maxConcurrentPositions = 3,
    int walkForwardSplits = 3,
  }) async {
    try {
      final res = await _httpClient.post(
        Uri.parse('$baseUrl/api/market/portfolio-backtest'),
        headers: _getAuthHeaders(),
        body: jsonEncode({
          'symbols': symbols,
          'period': period,
          'interval': interval,
          'strategy': strategy,
          'capital': capital,
          'max_concurrent_positions': maxConcurrentPositions,
          'walk_forward_splits': walkForwardSplits,
        }),
      ).timeout(const Duration(seconds: 45));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      }
    } catch (e) {
      debugPrint("API Error running portfolio backtest: $e");
    }
    return null;
  }

  Future<Map<String, dynamic>?> fetchStockAnalysis(String symbol) async {
    final cleanSym = symbol.replaceAll(RegExp(r'\.(BO|NS)$'), '').trim().toUpperCase();
    if (cleanSym.isEmpty) return null;
    try {
      final res = await _httpClient
          .get(
            Uri.parse('$baseUrl/api/stocks/${Uri.encodeComponent(cleanSym)}/analysis'),
            headers: _getAuthHeaders(),
          )
          .timeout(const Duration(seconds: 20));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      }
    } catch (e) {
      debugPrint("API Error fetching stock analysis for $cleanSym: $e");
    }
    return null;
  }

  Future<Map<String, dynamic>?> fetchStrategyBacktest({
    required String symbol,
    String period = '1y',
    String interval = '1d',
    String strategy = 'camarilla_breakout',
    double capital = 200000.0,
    double riskBudget = 2000.0,
  }) async {
    final cleanSym = symbol.trim().toUpperCase();
    try {
      final uri = Uri.parse('$baseUrl/api/market/backtest').replace(
        queryParameters: {
          'symbol': cleanSym,
          'period': period,
          'interval': interval,
          'strategy': strategy,
          'capital': capital.toString(),
          'risk_budget': riskBudget.toString(),
        },
      );
      final res = await _httpClient.get(uri, headers: _getAuthHeaders()).timeout(const Duration(seconds: 35));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      } else {
        debugPrint("API Error fetching backtest for $cleanSym (HTTP ${res.statusCode}): ${res.body}");
        return null;
      }
    } catch (e) {
      debugPrint("API Error executing backtest for $cleanSym: $e");
      return null;
    }
  }

  /// Fetches L1/L2 Market Depth (up to 5 Bid/Ask levels) from the backend.
  Future<Map<String, dynamic>?> fetchStockDepth(
    String symbol, {
    String exchange = 'NSE',
  }) async {
    final cleanSym = symbol.trim().toUpperCase();
    try {
      final uri = Uri.parse(
        '$baseUrl/api/stocks/${Uri.encodeComponent(cleanSym)}/depth',
      ).replace(queryParameters: {'exchange': exchange});
      final res = await _httpClient
          .get(uri, headers: _getAuthHeaders())
          .timeout(const Duration(seconds: 10));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      }
    } catch (e) {
      debugPrint("API Error fetching market depth for $cleanSym: $e");
    }
    return null;
  }

  /// Evaluates Black-Scholes-Merton Greeks and expiry/T+0 payoff curve for an F&O legs strategy.
  Future<Map<String, dynamic>?> evaluateOptionsPayoff({
    required double spot,
    required double daysToExpiry,
    required List<Map<String, dynamic>> legs,
    double ratePct = 6.5,
  }) async {
    try {
      final res = await _httpClient
          .post(
            Uri.parse('$baseUrl/api/market/options/payoff'),
            headers: _getAuthHeaders(),
            body: jsonEncode({
              'spot': spot,
              'days_to_expiry': daysToExpiry,
              'rate_pct': ratePct,
              'legs': legs,
            }),
          )
          .timeout(const Duration(seconds: 15));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      }
    } catch (e) {
      debugPrint("API Error evaluating F&O payoff: $e");
    }
    return null;
  }

  /// Single-RTT Workspace Bootstrap Aggregator (no client DB cache).
  Future<Map<String, dynamic>?> fetchBootstrap(String userId) async {
    try {
      final uri = Uri.parse('$baseUrl/api/v1/bootstrap').replace(queryParameters: {'user_id': userId});
      final res = await _httpClient.get(uri, headers: _getAuthHeaders()).timeout(const Duration(seconds: 12));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      }
    } catch (e) {
      debugPrint("API Error fetching bootstrap: $e");
    }
    return null;
  }

  /// Fetches live NSE Option Chain strikes (ATM +/- 12), expiries, PCR, and Max Pain.
  Future<Map<String, dynamic>?> fetchOptionsChain(String symbol, {String? expiry}) async {
    final cleanSym = symbol.trim().toUpperCase();
    try {
      final q = <String, String>{'symbol': cleanSym};
      if (expiry != null && expiry.isNotEmpty) q['expiry'] = expiry;
      final uri = Uri.parse('$baseUrl/api/market/options/chain').replace(queryParameters: q);
      final res = await _httpClient.get(uri, headers: _getAuthHeaders()).timeout(const Duration(seconds: 12));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      }
    } catch (e) {
      debugPrint("API Error fetching options chain for $cleanSym: $e");
    }
    return null;
  }

  /// Executes multi-leg F&O basket order under a shared basket_id.
  Future<Map<String, dynamic>?> placeBasketOrder({
    required String userId,
    required bool isPaper,
    required String strategyName,
    required List<Map<String, dynamic>> legs,
  }) async {
    try {
      final res = await _httpClient
          .post(
            Uri.parse('$baseUrl/api/v1/orders/basket'),
            headers: _getAuthHeaders(),
            body: jsonEncode({
              'user_id': userId,
              'is_paper': isPaper,
              'strategy_name': strategyName,
              'legs': legs,
            }),
          )
          .timeout(const Duration(seconds: 20));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      }
      return jsonDecode(res.body) as Map<String, dynamic>;
    } catch (e) {
      debugPrint("API Error placing basket order: $e");
    }
    return null;
  }

  /// Backtests a user-defined quantitative AST rule without eval/exec.
  Future<Map<String, dynamic>?> backtestCustomRule({
    required String symbol,
    required Map<String, dynamic> conditionsJson,
    String period = '1y',
  }) async {
    try {
      final res = await _httpClient
          .post(
            Uri.parse('$baseUrl/api/v1/rules/backtest'),
            headers: _getAuthHeaders(),
            body: jsonEncode({
              'symbol': symbol.trim().toUpperCase(),
              'period': period,
              'interval': '1d',
              'conditions_json': conditionsJson,
            }),
          )
          .timeout(const Duration(seconds: 35));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      }
    } catch (e) {
      debugPrint("API Error backtesting custom rule: $e");
    }
    return null;
  }

  /// Persists a custom quant rule & returns its signed TradingView webhook secret once.
  Future<Map<String, dynamic>?> createCustomRule({
    required String userId,
    required String name,
    required String symbol,
    required Map<String, dynamic> conditionsJson,
    String executionMode = 'CONFIRM',
    bool isPaper = true,
  }) async {
    try {
      final res = await _httpClient
          .post(
            Uri.parse('$baseUrl/api/v1/rules'),
            headers: _getAuthHeaders(),
            body: jsonEncode({
              'user_id': userId,
              'name': name,
              'symbol': symbol.trim().toUpperCase(),
              'exchange': 'NSE',
              'action': 'BUY',
              'order_type': 'LIMIT',
              'quantity': 1,
              'product': 'cash',
              'conditions_json': conditionsJson,
              'execution_mode': executionMode,
              'is_paper': isPaper,
            }),
          )
          .timeout(const Duration(seconds: 15));
      if (res.statusCode == 200) {
        return jsonDecode(res.body) as Map<String, dynamic>;
      }
    } catch (e) {
      debugPrint("API Error creating custom rule: $e");
    }
    return null;
  }

  /// Fetches saved custom quant rules for the user.
  Future<List<Map<String, dynamic>>> fetchCustomRules(String userId) async {
    try {
      final uri = Uri.parse('$baseUrl/api/v1/rules').replace(queryParameters: {'user_id': userId});
      final res = await _httpClient.get(uri, headers: _getAuthHeaders()).timeout(const Duration(seconds: 12));
      if (res.statusCode == 200) {
        final data = jsonDecode(res.body) as Map<String, dynamic>;
        final list = data['rules'] as List? ?? [];
        return list.map((e) => Map<String, dynamic>.from(e as Map)).toList();
      }
    } catch (e) {
      debugPrint("API Error fetching custom rules: $e");
    }
    return [];
  }

  /// Pauses or resumes a saved custom rule.
  Future<bool> toggleCustomRule({
    required String userId,
    required String ruleId,
    required bool isActive,
  }) async {
    try {
      final uri = Uri.parse('$baseUrl/api/v1/rules/${Uri.encodeComponent(ruleId)}').replace(
        queryParameters: {'user_id': userId, 'is_active': isActive.toString()},
      );
      final res = await _httpClient.patch(uri, headers: _getAuthHeaders()).timeout(const Duration(seconds: 10));
      return res.statusCode == 200;
    } catch (e) {
      debugPrint("API Error toggling custom rule: $e");
    }
    return false;
  }

  /// Deletes a saved custom rule.
  Future<bool> deleteCustomRule({
    required String userId,
    required String ruleId,
  }) async {
    try {
      final uri = Uri.parse('$baseUrl/api/v1/rules/${Uri.encodeComponent(ruleId)}').replace(
        queryParameters: {'user_id': userId},
      );
      final res = await _httpClient.delete(uri, headers: _getAuthHeaders()).timeout(const Duration(seconds: 10));
      return res.statusCode == 200;
    } catch (e) {
      debugPrint("API Error deleting custom rule: $e");
    }
    return false;
  }
}

