import 'dart:async';
import 'dart:ui';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:provider/provider.dart';
import 'config/theme.dart';
import 'widgets/custom_widgets.dart';
import 'screens/auth_screen.dart';
import 'screens/icici_credentials_screen.dart';
import 'screens/dashboard_screen.dart';
import 'screens/alerts_screen.dart';
import 'screens/notification_settings_screen.dart';
import 'screens/watchlist_screen.dart';
import 'services/supabase_service.dart';
import 'services/fcm_service.dart';
import 'providers/watchlist_provider.dart';
import 'providers/alerts_provider.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await SupabaseService.initialize();
  await FcmService().initialize();
  runApp(
    MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => WatchlistProvider()),
        ChangeNotifierProvider(create: (_) => AlertsProvider()),
      ],
      child: const StokVigilApp(),
    ),
  );
}

class StokVigilApp extends StatelessWidget {
  const StokVigilApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'StokVigil AI',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.darkTheme,
      home: const MainNavigationWrapper(),
    );
  }
}

class MainNavigationWrapper extends StatefulWidget {
  const MainNavigationWrapper({super.key});

  @override
  State<MainNavigationWrapper> createState() => _MainNavigationWrapperState();
}

class _MainNavigationWrapperState extends State<MainNavigationWrapper> with WidgetsBindingObserver {
  int _currentIndex = 0;
  StreamSubscription<AuthState>? _authSubscription;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _checkInitialDeepLink();

    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        _initializeProviders();
      }
    });

    if (SupabaseService.isConfigured) {
      _authSubscription = SupabaseService().client.auth.onAuthStateChange.listen((data) {
        if (mounted) {
          setState(() {
            _currentIndex = 0;
          });
          _initializeProviders();
        }
      });
    }
  }

  void _initializeProviders() {
    final user = SupabaseService().currentUser;
    if (user != null) {
      context.read<WatchlistProvider>().initialize(user.id);
      context.read<AlertsProvider>().initialize(user.id);
    } else {
      context.read<WatchlistProvider>().clear();
      context.read<AlertsProvider>().clear();
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _authSubscription?.cancel();
    super.dispose();
  }

  void _checkInitialDeepLink() {
    final route = WidgetsBinding.instance.platformDispatcher.defaultRouteName;
    _handleIncomingDeepLink(route);
  }

  @override
  Future<bool> didPushRouteInformation(RouteInformation routeInformation) {
    _handleIncomingDeepLink(routeInformation.uri.toString());
    return super.didPushRouteInformation(routeInformation);
  }

  @override
  Future<bool> didPushRoute(String route) {
    _handleIncomingDeepLink(route);
    return super.didPushRoute(route);
  }

  void _handleIncomingDeepLink(String? rawRoute) {
    if (rawRoute == null || rawRoute.isEmpty) return;
    if (rawRoute.contains("apisession=") ||
        rawRoute.contains("request_token=") ||
        rawRoute.contains("auth_token=") ||
        rawRoute.contains("breeze-callback")) {
      String? token;
      try {
        final uri = Uri.parse(rawRoute);
        token = uri.queryParameters['apisession'] ??
            uri.queryParameters['request_token'] ??
            uri.queryParameters['auth_token'];
      } catch (_) {}
      if (token == null) {
        for (final key in ['apisession=', 'request_token=', 'auth_token=']) {
          if (rawRoute.contains(key)) {
            token = rawRoute.split(key)[1].split("&")[0];
            break;
          }
        }
      }
      if (token != null && token.isNotEmpty) {
        token = Uri.decodeComponent(token).trim();
        // In-memory token delivery strictly to credential setup (zero clipboard sniffing exposure)
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) {
            _openCredentialsSetup(initialToken: token);
          }
        });
      }
    }
  }

  void _onTabTapped(int index) {
    setState(() => _currentIndex = index);
  }

  void _openCredentialsSetup({String? initialToken}) {
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (context) => IciciCredentialsScreen(
          initialSessionToken: initialToken,
          onSaved: () {
            Navigator.of(context).pop();
            setState(() {});
          },
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final currentUser = SupabaseService().currentUser;

    // Strict Authentication Guard
    if (currentUser == null) {
      return AuthScreen(
        onLoginSuccess: () {
          setState(() {});
          _initializeProviders();
        },
      );
    }

    final pages = [
      DashboardScreen(onOpenCredentials: _openCredentialsSetup),
      const AlertsScreen(),
      const WatchlistScreen(),
      const NotificationSettingsScreen(),
    ];

    return Scaffold(
      extendBody: true,
      body: Stack(
        children: [
          // Warm Smoked Architectural Liquid Glass Backdrop
          const Positioned.fill(
            child: AmbientGlassBackground(),
          ),
          IndexedStack(
            index: _currentIndex,
            children: pages,
          ),
        ],
      ),
      bottomNavigationBar: SafeArea(
        top: false,
        child: Container(
          margin: const EdgeInsets.fromLTRB(16, 0, 16, 12),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(999),
            boxShadow: const [
              BoxShadow(
                color: Color(0x8C000000),
                blurRadius: 28,
                offset: Offset(0, 10),
              ),
            ],
          ),
          child: ClipRRect(
            borderRadius: BorderRadius.circular(999),
            child: BackdropFilter(
              filter: ImageFilter.blur(sigmaX: 24, sigmaY: 24),
              child: Container(
                constraints: const BoxConstraints(minHeight: 64),
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                decoration: BoxDecoration(
                  gradient: const LinearGradient(
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                    colors: [Color(0x28FFF8EE), Color(0x421A1613)],
                  ),
                  borderRadius: BorderRadius.circular(999),
                  border: Border.all(color: AppTheme.rimSpecular.withOpacity(0.62), width: 1.25),
                ),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceAround,
                  children: [
                    _buildNavItem(0, 'Home', Icons.bar_chart_rounded, Icons.bar_chart_rounded),
                    _buildNavItem(1, 'Alerts', Icons.notifications_none_rounded, Icons.notifications_rounded),
                    _buildNavItem(2, 'Watchlist', Icons.format_list_bulleted_rounded, Icons.format_list_bulleted_rounded),
                    _buildNavItem(3, 'Settings', Icons.settings_outlined, Icons.settings_rounded),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildNavItem(int index, String label, IconData icon, IconData activeIcon) {
    final isSelected = _currentIndex == index;

    return Expanded(
      child: InkWell(
        onTap: () {
          HapticFeedback.selectionClick();
          _onTabTapped(index);
        },
        splashColor: Colors.transparent,
        highlightColor: Colors.transparent,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            AnimatedContainer(
              duration: const Duration(milliseconds: 200),
              width: 38,
              height: 30,
              decoration: BoxDecoration(
                color: isSelected ? AppTheme.primaryAmber : Colors.transparent,
                borderRadius: BorderRadius.circular(999),
                boxShadow: isSelected
                    ? [
                        BoxShadow(
                          color: AppTheme.primaryAmber.withOpacity(0.48),
                          blurRadius: 14,
                        ),
                      ]
                    : null,
              ),
              child: Icon(
                isSelected ? activeIcon : icon,
                color: isSelected ? const Color(0xFF0E0D0C) : AppTheme.textSecondary,
                size: 19,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                color: isSelected ? AppTheme.textPrimary : AppTheme.textMuted,
                fontWeight: isSelected ? FontWeight.w800 : FontWeight.w600,
                fontSize: 10,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
