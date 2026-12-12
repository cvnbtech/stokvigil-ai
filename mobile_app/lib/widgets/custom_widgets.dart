import 'dart:ui';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:local_auth/local_auth.dart';
import '../config/theme.dart';
import '../services/api_service.dart';
import '../services/supabase_service.dart';
import '../screens/backtest_screen.dart';

// ─────────────────────────────────────────────
// OFFICIAL 4-COLOR GOOGLE 'G' LOGO WIDGET
// ─────────────────────────────────────────────
class OfficialGoogleLogo extends StatelessWidget {
  final double size;
  const OfficialGoogleLogo({super.key, this.size = 22});

  @override
  Widget build(BuildContext context) {
    return CustomPaint(
      size: Size(size, size),
      painter: _GoogleLogoPainter(),
    );
  }
}

class _GoogleLogoPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final double s = size.width;
    final double scale = s / 24.0;

    canvas.save();
    canvas.scale(scale, scale);

    // 1. Blue Arm & Right Arc (#4285F4)
    final Path bluePath = Path()
      ..moveTo(22.56, 12.25)
      ..cubicTo(22.56, 11.47, 22.49, 10.72, 22.36, 10.0)
      ..lineTo(12.0, 10.0)
      ..lineTo(12.0, 14.26)
      ..lineTo(17.92, 14.26)
      ..cubicTo(17.66, 15.63, 16.88, 16.79, 15.71, 17.57)
      ..lineTo(15.71, 20.34)
      ..lineTo(19.28, 20.34)
      ..cubicTo(21.36, 18.42, 22.56, 15.6, 22.56, 12.25);
    canvas.drawPath(bluePath, Paint()..color = const Color(0xFF4285F4)..style = PaintingStyle.fill);

    // 2. Green Bottom Arc (#34A853)
    final Path greenPath = Path()
      ..moveTo(12.0, 23.0)
      ..cubicTo(14.97, 23.0, 17.46, 22.02, 19.28, 20.34)
      ..lineTo(15.71, 17.57)
      ..cubicTo(14.73, 18.23, 13.48, 18.63, 12.0, 18.63)
      ..cubicTo(9.14, 18.63, 6.71, 16.7, 5.84, 14.1)
      ..lineTo(2.18, 14.1)
      ..lineTo(2.18, 16.94)
      ..cubicTo(3.99, 20.53, 7.7, 23.0, 12.0, 23.0);
    canvas.drawPath(greenPath, Paint()..color = const Color(0xFF34A853)..style = PaintingStyle.fill);

    // 3. Yellow Left Arc (#FBBC05)
    final Path yellowPath = Path()
      ..moveTo(5.84, 14.1)
      ..cubicTo(5.62, 13.44, 5.49, 12.74, 5.49, 12.0)
      ..cubicTo(5.49, 11.26, 5.62, 10.56, 5.84, 9.9)
      ..lineTo(5.84, 7.06)
      ..lineTo(2.18, 7.06)
      ..cubicTo(1.43, 8.55, 1.0, 10.22, 1.0, 12.0)
      ..cubicTo(1.0, 13.78, 1.43, 15.45, 2.18, 16.94)
      ..lineTo(5.84, 14.1);
    canvas.drawPath(yellowPath, Paint()..color = const Color(0xFFFBBC05)..style = PaintingStyle.fill);

    // 4. Red Top Arc (#EA4335)
    final Path redPath = Path()
      ..moveTo(12.0, 5.38)
      ..cubicTo(13.62, 5.38, 15.06, 5.94, 16.21, 7.02)
      ..lineTo(19.36, 3.87)
      ..cubicTo(17.45, 2.09, 14.97, 1.0, 12.0, 1.0)
      ..cubicTo(7.7, 1.0, 3.99, 3.47, 2.18, 7.06)
      ..lineTo(5.84, 9.9)
      ..cubicTo(6.71, 7.3, 9.14, 5.38, 12.0, 5.38);
    canvas.drawPath(redPath, Paint()..color = const Color(0xFFEA4335)..style = PaintingStyle.fill);

    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

// ─────────────────────────────────────────────
// BLINKING PULSE LIVE DOT (MATCHES WEB PORTAL)
// ─────────────────────────────────────────────
class BlinkingLiveDot extends StatefulWidget {
  final Color color;
  final double size;
  final String? label;

  const BlinkingLiveDot({
    super.key,
    this.color = AppTheme.primaryEmerald,
    this.size = 6.0,
    this.label,
  });

  @override
  State<BlinkingLiveDot> createState() => _BlinkingLiveDotState();
}

class _BlinkingLiveDotState extends State<BlinkingLiveDot> with SingleTickerProviderStateMixin {
  late AnimationController _controller;
  late Animation<double> _animation;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1000),
    )..repeat(reverse: true);
    _animation = Tween<double>(begin: 0.30, end: 1.0).animate(
      CurvedAnimation(parent: _controller, curve: Curves.easeInOut),
    );
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _animation,
      builder: (context, child) {
        return Opacity(
          opacity: _animation.value,
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: widget.size,
                height: widget.size,
                decoration: BoxDecoration(
                  color: widget.color,
                  shape: BoxShape.circle,
                  boxShadow: [
                    BoxShadow(
                      color: widget.color.withOpacity(_animation.value * 0.9),
                      blurRadius: 6.0 * _animation.value,
                      spreadRadius: 1.5 * _animation.value,
                    ),
                  ],
                ),
              ),
              if (widget.label != null) ...[
                const SizedBox(width: 5),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                  decoration: BoxDecoration(
                    color: const Color(0x660E0D0C),
                    borderRadius: BorderRadius.circular(999),
                  ),
                  child: Text(
                    widget.label!,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Color(0xFF6EE7B7),
                      fontSize: 9.5,
                      fontWeight: FontWeight.w800,
                      letterSpacing: 0.25,
                    ),
                  ),
                ),
              ],
            ],
          ),
        );
      },
    );
  }
}

// ─────────────────────────────────────────────
// OFFICIAL STOKVIGIL BRAND HEADER
// ─────────────────────────────────────────────
class StokVigilBrandHeader extends StatelessWidget {
  final double logoSize;
  final Widget? trailing;

  const StokVigilBrandHeader({
    super.key,
    this.logoSize = 34,
    this.trailing,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Expanded(
          child: GestureDetector(
            onTap: () {},
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                TradingAILogo(size: logoSize),
                const SizedBox(width: 10),
                Flexible(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      FittedBox(
                        fit: BoxFit.scaleDown,
                        alignment: Alignment.centerLeft,
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            const Text(
                              "StokVigil ",
                              style: TextStyle(
                                color: Colors.white,
                                fontSize: 17,
                                fontWeight: FontWeight.w900,
                                letterSpacing: -0.3,
                              ),
                            ),
                            ShaderMask(
                              shaderCallback: (bounds) => AppTheme.logoGradient.createShader(bounds),
                              child: const Text(
                                "AI",
                                style: TextStyle(
                                  color: Colors.white,
                                  fontSize: 17,
                                  fontWeight: FontWeight.w900,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                      const FittedBox(
                        fit: BoxFit.scaleDown,
                        alignment: Alignment.centerLeft,
                        child: BlinkingLiveDot(
                          size: 6,
                          label: "NSE/BSE LIVE 09:15–15:30",
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
        if (trailing != null) ...[
          const SizedBox(width: 8),
          trailing!,
        ],
      ],
    );
  }
}

// ─────────────────────────────────────────────
// OFFICIAL TRADING AI LOGO EMBLEM (MATCHES WEB PORTAL)
// ─────────────────────────────────────────────
class TradingAILogo extends StatelessWidget {
  final double size;

  const TradingAILogo({super.key, this.size = 36});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(size * 0.28),
        boxShadow: const [
          BoxShadow(color: Color(0x55F97316), blurRadius: 14, offset: Offset(0, 4)),
        ],
      ),
      child: CustomPaint(
        size: Size(size, size),
        painter: CandlestickBreakoutLogoPainter(),
      ),
    );
  }
}

class CandlestickBreakoutLogoPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final s = size.width / 52.0;

    // 1. Background Squircle (#1E1A16 -> #0E0D0C)
    final bgPaint = Paint()
      ..shader = const LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [Color(0xFF1E1A16), Color(0xFF0E0D0C)],
      ).createShader(Rect.fromLTWH(0, 0, size.width, size.height));

    final rrect = RRect.fromRectAndRadius(
      Rect.fromLTWH(0, 0, size.width, size.height),
      Radius.circular(14.0 * s),
    );
    canvas.drawRRect(rrect, bgPaint);

    // Warm Specular Rim Border
    final borderPaint = Paint()
      ..color = const Color(0x4DFFF0DC)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.5 * s;
    canvas.drawRRect(rrect, borderPaint);

    // 2. Candlesticks Underneath
    // Green Candlestick
    final greenLine = Paint()
      ..color = const Color(0x9934D399)
      ..strokeWidth = 1.2 * s;
    canvas.drawLine(Offset(14 * s, 18 * s), Offset(14 * s, 38 * s), greenLine);

    final greenBody = Paint()..color = const Color(0xD934D399);
    canvas.drawRRect(
      RRect.fromRectAndRadius(Rect.fromLTWH(12 * s, 22 * s, 4 * s, 12 * s), Radius.circular(1 * s)),
      greenBody,
    );

    // Red Candlestick
    final redLine = Paint()
      ..color = const Color(0x99FB7185)
      ..strokeWidth = 1.2 * s;
    canvas.drawLine(Offset(24 * s, 24 * s), Offset(24 * s, 40 * s), redLine);

    final redBody = Paint()..color = const Color(0xD9FB7185);
    canvas.drawRRect(
      RRect.fromRectAndRadius(Rect.fromLTWH(22 * s, 27 * s, 4 * s, 8 * s), Radius.circular(1 * s)),
      redBody,
    );

    // Gold Candlestick
    final goldLine = Paint()
      ..color = const Color(0x99FACC15)
      ..strokeWidth = 1.2 * s;
    canvas.drawLine(Offset(34 * s, 10 * s), Offset(34 * s, 36 * s), goldLine);

    final goldBody = Paint()..color = const Color(0xE6FACC15);
    canvas.drawRRect(
      RRect.fromRectAndRadius(Rect.fromLTWH(32 * s, 14 * s, 4 * s, 18 * s), Radius.circular(1 * s)),
      goldBody,
    );

    // 3. Overlaid Up-Down-Up Breakout Arrow Path
    final arrowShader = const LinearGradient(
      begin: Alignment.bottomLeft,
      end: Alignment.topRight,
      colors: [Color(0xFFFACC15), Color(0xFFF97316), Color(0xFFFB7185)],
    ).createShader(Rect.fromLTWH(4 * s, 6 * s, 44 * s, 38 * s));

    final arrowPath = Path()
      ..moveTo(6 * s, 38 * s)
      ..lineTo(14 * s, 22 * s)
      ..lineTo(24 * s, 31 * s)
      ..lineTo(38 * s, 11 * s);

    // Glow Layer
    final glowPaint = Paint()
      ..shader = arrowShader
      ..strokeWidth = 5.5 * s
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round
      ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 2.5);
    canvas.drawPath(arrowPath, glowPaint);

    // Core Arrow Line
    final linePaint = Paint()
      ..shader = arrowShader
      ..strokeWidth = 3.5 * s
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    canvas.drawPath(arrowPath, linePaint);

    // Arrowhead Triangle
    final headPath = Path()
      ..moveTo(44 * s, 6 * s)
      ..lineTo(32 * s, 11 * s)
      ..lineTo(38 * s, 19 * s)
      ..close();

    final headPaint = Paint()
      ..shader = arrowShader
      ..style = PaintingStyle.fill;
    canvas.drawPath(headPath, headPaint);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

// ─────────────────────────────────────────────
// AMBIENT SMOKED ARCHITECTURAL GLASS BACKDROP (LUMINOUS BOKEH)
// ─────────────────────────────────────────────
class AmbientGlassBackground extends StatelessWidget {
  const AmbientGlassBackground({super.key});

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFF1E1915), Color(0xFF0F0D0B), Color(0xFF171310)],
        ),
      ),
      child: Stack(
        children: [
          // Top-center warm golden pendant lamp bokeh
          Positioned(
            top: -55,
            left: 55,
            child: Container(
              width: 260,
              height: 260,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                gradient: RadialGradient(
                  colors: [
                    const Color(0xFFFFE6AF).withOpacity(0.54),
                    const Color(0xFFF59E0B).withOpacity(0.24),
                    Colors.transparent,
                  ],
                ),
              ),
            ),
          ),
          // Mid-left amber floor lamp glow
          Positioned(
            top: 200,
            left: -75,
            child: Container(
              width: 240,
              height: 240,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                gradient: RadialGradient(
                  colors: [
                    const Color(0xFFFFD085).withOpacity(0.46),
                    const Color(0xFFF97316).withOpacity(0.20),
                    Colors.transparent,
                  ],
                ),
              ),
            ),
          ),
          // Mid-right warm sconce bokeh
          Positioned(
            top: 130,
            right: -70,
            child: Container(
              width: 250,
              height: 250,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                gradient: RadialGradient(
                  colors: [
                    const Color(0xFFFFD892).withOpacity(0.42),
                    const Color(0xFFEAB308).withOpacity(0.18),
                    Colors.transparent,
                  ],
                ),
              ),
            ),
          ),
          // Lower-left deep architectural teal contrast
          Positioned(
            bottom: -95,
            left: -40,
            child: Container(
              width: 310,
              height: 310,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                gradient: RadialGradient(
                  colors: [
                    const Color(0xFF226874).withOpacity(0.44),
                    Colors.transparent,
                  ],
                ),
              ),
            ),
          ),
          // Lower-right warm amber-coral reflection
          Positioned(
            bottom: -70,
            right: -35,
            child: Container(
              width: 260,
              height: 260,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                gradient: RadialGradient(
                  colors: [
                    const Color(0xFFF97316).withOpacity(0.28),
                    Colors.transparent,
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────
// FLOATING LIQUID GLASS SURFACE (BACKDROP BLUR)
// ─────────────────────────────────────────────
class LiquidGlassSurface extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry? padding;
  final EdgeInsetsGeometry? margin;
  final double borderRadius;
  final double blurSigma;
  final Color? tintColor;
  final Color? borderColor;

  const LiquidGlassSurface({
    super.key,
    required this.child,
    this.padding,
    this.margin,
    this.borderRadius = 24,
    this.blurSigma = 22,
    this.tintColor,
    this.borderColor,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: margin,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(borderRadius),
        boxShadow: const [
          BoxShadow(
            color: Color(0x73000000),
            blurRadius: 28,
            offset: Offset(0, 12),
          ),
        ],
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(borderRadius),
        child: BackdropFilter(
          filter: ImageFilter.blur(sigmaX: blurSigma, sigmaY: blurSigma),
          child: Container(
            padding: padding ?? const EdgeInsets.all(16),
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [
                  tintColor ?? const Color(0x28FFF8EE),
                  const Color(0x3D1A1613),
                ],
              ),
              borderRadius: BorderRadius.circular(borderRadius),
              border: Border.all(
                color: borderColor ?? AppTheme.rimSpecular.withOpacity(0.45),
                width: 1.2,
              ),
            ),
            child: child,
          ),
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────
// CIRCULAR GLASS ORB QUICK-ACTION BUTTON
// ─────────────────────────────────────────────
class CircularOrbButton extends StatelessWidget {
  final String label;
  final IconData icon;
  final Color? accentColor;
  final bool active;
  final VoidCallback onTap;

  const CircularOrbButton({
    super.key,
    required this.label,
    required this.icon,
    this.accentColor,
    this.active = false,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: () {
        HapticFeedback.lightImpact();
        onTap();
      },
      behavior: HitTestBehavior.opaque,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: active ? AppTheme.primaryAmber : const Color(0x14FFFFFF),
              border: Border.all(
                color: active
                    ? Colors.white.withOpacity(0.45)
                    : AppTheme.rimSpecular.withOpacity(0.28),
                width: 1,
              ),
              boxShadow: active
                  ? [
                      BoxShadow(
                        color: AppTheme.primaryAmber.withOpacity(0.45),
                        blurRadius: 16,
                      ),
                    ]
                  : const [
                      BoxShadow(
                        color: Color(0x40000000),
                        blurRadius: 10,
                        offset: Offset(0, 4),
                      ),
                    ],
            ),
            child: Icon(
              icon,
              size: 19,
              color: active ? const Color(0xFF0E0D0C) : (accentColor ?? AppTheme.textPrimary),
            ),
          ),
          const SizedBox(height: 5),
          Text(
            label,
            style: TextStyle(
              color: active ? AppTheme.textPrimary : AppTheme.textSecondary,
              fontSize: 10.5,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────
// PORTFOLIO SAFETY DONUT RING
// ─────────────────────────────────────────────
class PortfolioSafetyRing extends StatelessWidget {
  final int percent;
  final double size;

  const PortfolioSafetyRing({super.key, required this.percent, this.size = 64});

  @override
  Widget build(BuildContext context) {
    final clamped = percent.clamp(0, 100);
    final showCenterText = size >= 40;
    final strokeW = size < 40 ? 3.5 : 6.5;
    return SizedBox(
      width: size,
      height: size,
      child: Stack(
        alignment: Alignment.center,
        children: [
          CustomPaint(
            size: Size(size, size),
            painter: _SafetyRingPainter(percent: clamped, strokeWidth: strokeW),
          ),
          if (showCenterText)
            FittedBox(
              fit: BoxFit.scaleDown,
              child: Text(
                "$clamped%",
                maxLines: 1,
                style: TextStyle(
                  color: AppTheme.textPrimary,
                  fontSize: (size * 0.21).clamp(10.0, 14.0),
                  fontWeight: FontWeight.w900,
                ),
              ),
            )
          else
            Container(
              width: 5.5,
              height: 5.5,
              decoration: BoxDecoration(
                color: clamped >= 70 ? AppTheme.gold : AppTheme.primaryAmber,
                shape: BoxShape.circle,
              ),
            ),
        ],
      ),
    );
  }
}

class _SafetyRingPainter extends CustomPainter {
  final int percent;
  final double strokeWidth;
  const _SafetyRingPainter({required this.percent, this.strokeWidth = 6.5});

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = (size.width / 2) - (strokeWidth * 0.75);
    final trackPaint = Paint()
      ..color = const Color(0x28FFF0DC)
      ..style = PaintingStyle.stroke
      ..strokeWidth = strokeWidth;
    canvas.drawCircle(center, radius, trackPaint);

    final sweep = (percent / 100.0) * 2 * 3.14159265;
    final arcColor = percent >= 70
        ? AppTheme.gold
        : (percent >= 45 ? AppTheme.primaryAmber : AppTheme.dangerRose);
    final arcPaint = Paint()
      ..color = arcColor
      ..style = PaintingStyle.stroke
      ..strokeWidth = strokeWidth
      ..strokeCap = StrokeCap.round;
    canvas.drawArc(
      Rect.fromCircle(center: center, radius: radius),
      -3.14159265 / 2,
      sweep,
      false,
      arcPaint,
    );
  }

  @override
  bool shouldRepaint(covariant _SafetyRingPainter oldDelegate) => oldDelegate.percent != percent;
}

// ─────────────────────────────────────────────
// REUSABLE GLASS CARD WIDGET (FAST SHADER FOR 120HZ LISTS)
// ─────────────────────────────────────────────
class GlassCard extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry? padding;
  final EdgeInsetsGeometry? margin;
  final Color? borderColor;
  final Color? backgroundColor;
  final VoidCallback? onTap;

  const GlassCard({
    super.key,
    required this.child,
    this.padding,
    this.margin,
    this.borderColor,
    this.backgroundColor,
    this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    Widget cardContent = Container(
      margin: margin,
      padding: padding ?? const EdgeInsets.all(16),
      decoration: BoxDecoration(
        gradient: backgroundColor == null
            ? const LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [Color(0x2AFFFAF0), Color(0x10FFF8EE), Color(0x4614110F)],
                stops: [0.0, 0.36, 1.0],
              )
            : null,
        color: backgroundColor,
        borderRadius: BorderRadius.circular(22),
        border: Border.all(
          color: borderColor ?? const Color(0x3DFFF4E4),
          width: 1.15,
        ),
        boxShadow: const [
          BoxShadow(
            color: Color(0x59000000),
            blurRadius: 24,
            offset: Offset(0, 8),
          ),
        ],
      ),
      child: child,
    );

    if (onTap != null) {
      return GestureDetector(
        onTap: onTap,
        child: cardContent,
      );
    }
    return cardContent;
  }
}

// ─────────────────────────────────────────────
// SIGNAL BADGE WIDGET
// ─────────────────────────────────────────────
class SignalBadge extends StatelessWidget {
  final String label;
  final String type; // 'strong_buy', 'buy', 'volume', 'breakout', 'hold', 'neutral', 'med', 'sell', 'capital_preservation_exit', 'intraday_mis_short'
  final Color? colorOverride;

  const SignalBadge({
    super.key,
    required this.label,
    required this.type,
    this.colorOverride,
  });

  @override
  Widget build(BuildContext context) {
    Color bg;
    Color border;
    Color text;
    Widget? leadingIcon;

    final typeLower = type.toLowerCase();
    final labelUpper = label.toUpperCase();
    final isCapExit = typeLower.contains('capital_preservation') || labelUpper.contains('CAPITAL PRESERVATION');
    final isMisShort = typeLower.contains('mis_short') || labelUpper.contains('MIS SHORT') || labelUpper.contains('INTRADAY MIS');

    if (isCapExit) {
      bg = AppTheme.dangerRose.withOpacity(0.22);
      border = AppTheme.dangerRose;
      text = AppTheme.dangerRose;
      leadingIcon = const Padding(
        padding: EdgeInsets.only(right: 5),
        child: Icon(Icons.shield, color: AppTheme.dangerRose, size: 12),
      );
    } else if (isMisShort) {
      bg = AppTheme.secondaryAmber.withOpacity(0.20);
      border = AppTheme.secondaryAmber;
      text = AppTheme.secondaryAmber;
      leadingIcon = const Padding(
        padding: EdgeInsets.only(right: 5),
        child: Icon(Icons.flash_on, color: AppTheme.secondaryAmber, size: 12),
      );
    } else if (type == 'strong_buy' || type == 'buy' || type == 'high' || type == 'bullish') {
      bg = AppTheme.primaryEmerald.withOpacity(0.15);
      border = AppTheme.primaryEmerald;
      text = AppTheme.primaryEmerald;
    } else if (type == 'volume' || type == 'breakout') {
      bg = AppTheme.cyan.withOpacity(0.15);
      border = AppTheme.cyan;
      text = AppTheme.cyan;
    } else if (type == 'med' || type == 'moderate') {
      bg = AppTheme.secondaryAmber.withOpacity(0.15);
      border = AppTheme.secondaryAmber;
      text = AppTheme.secondaryAmber;
    } else if (type == 'hold' || type == 'neutral') {
      bg = AppTheme.textSecondary.withOpacity(0.15);
      border = AppTheme.textSecondary;
      text = AppTheme.textSecondary;
    } else {
      bg = AppTheme.dangerRose.withOpacity(0.15);
      border = AppTheme.dangerRose;
      text = AppTheme.dangerRose;
    }

    if (colorOverride != null) {
      bg = colorOverride!.withOpacity(0.15);
      border = colorOverride!;
      text = colorOverride!;
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: border, width: isCapExit || isMisShort ? 1.4 : 1.2),
        boxShadow: isCapExit
            ? [
                BoxShadow(
                  color: AppTheme.dangerRose.withOpacity(0.35),
                  blurRadius: 8,
                  spreadRadius: 1,
                )
              ]
            : (isMisShort
                ? [
                    BoxShadow(
                      color: AppTheme.secondaryAmber.withOpacity(0.25),
                      blurRadius: 6,
                    )
                  ]
                : null),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          if (leadingIcon != null) leadingIcon,
          Text(
            label,
            style: TextStyle(
              color: text,
              fontSize: 10,
              fontWeight: FontWeight.w900,
              letterSpacing: 0.5,
            ),
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────
// METRIC CHIP STRIP WIDGET
// ─────────────────────────────────────────────
class MetricChipStrip extends StatelessWidget {
  final Map<String, dynamic> metrics;

  const MetricChipStrip({super.key, required this.metrics});

  @override
  Widget build(BuildContext context) {
    if (metrics.isEmpty) return const SizedBox.shrink();

    // Extract nested or flat structures gracefully
    final flowData = metrics['flow_data'] is Map ? Map<String, dynamic>.from(metrics['flow_data']) : <String, dynamic>{};
    final technicals = metrics['technicals'] is Map ? Map<String, dynamic>.from(metrics['technicals']) : <String, dynamic>{};
    final macroData = metrics['macro_data'] is Map ? Map<String, dynamic>.from(metrics['macro_data']) : <String, dynamic>{};

    // 1. Delivery %
    final deliveryRaw = flowData['delivery_pct'] ?? metrics['delivery_pct'];
    final deliveryStr = deliveryRaw != null ? "$deliveryRaw%" : "-";

    // 2. RSI 15m
    final rsiRaw = technicals['rsi_15m'] ?? metrics['rsi_15m'];
    final rsiStr = rsiRaw != null ? (rsiRaw is num ? rsiRaw.toStringAsFixed(1) : rsiRaw.toString()) : "-";

    // 3. VWAP
    final vwapRaw = technicals['vwap'] ?? metrics['vwap'];
    final vwapStr = vwapRaw != null && (vwapRaw is num && vwapRaw > 0) ? "₹${(vwapRaw as num).toStringAsFixed(1)}" : "-";

    // 4. Institutional OI / Flow Bias
    final oiRaw = flowData['fo_oi_status'] ?? flowData['flow_bias'] ?? metrics['fo_oi_status'] ?? metrics['flow_bias'];
    final oiStr = oiRaw != null ? oiRaw.toString().replaceAll('_', ' ').trim() : "CASH";

    // 5. Wyckoff VSA Note
    final vsaNote = flowData['vsa_note'] ?? flowData['vsa_regime'] ?? metrics['vsa_regime'] ?? metrics['vsa_note'];
    final vsaStr = vsaNote != null ? vsaNote.toString().replaceAll('_', ' ').trim() : "";

    // 6. India VIX (optional badge)
    final vixRaw = macroData['india_vix'] ?? metrics['india_vix'];

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: const Color(0x12FFF8EE),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0x1CFFF0DC)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // 4-Column Key Metrics Strip
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              _buildMetricItem("DELIVERY", deliveryStr, AppTheme.cyan),
              _buildMetricItem("RSI (15M)", rsiStr, Colors.white),
              _buildMetricItem("VWAP", vwapStr, Colors.white),
              _buildMetricItem("F&O / OI", oiStr, AppTheme.primaryEmerald, flex: 14),
            ],
          ),
          if (vsaStr.isNotEmpty && vsaStr.toUpperCase() != "NONE") ...[
            const SizedBox(height: 8),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
              decoration: BoxDecoration(
                color: AppTheme.cyan.withOpacity(0.06),
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: AppTheme.cyan.withOpacity(0.2)),
              ),
              child: Row(
                children: [
                  const Text("⚡ ", style: TextStyle(fontSize: 10)),
                  Expanded(
                    child: Text(
                      "Wyckoff VSA: $vsaStr",
                      style: const TextStyle(
                        color: AppTheme.cyan,
                        fontSize: 10.5,
                        fontWeight: FontWeight.w700,
                        height: 1.3,
                      ),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  if (vixRaw != null) ...[
                    const SizedBox(width: 6),
                    Text(
                      "VIX: $vixRaw",
                      style: const TextStyle(color: AppTheme.textMuted, fontSize: 10, fontWeight: FontWeight.bold),
                    ),
                  ],
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildMetricItem(String label, String value, Color valueColor, {int flex = 10}) {
    return Expanded(
      flex: flex,
      child: Column(
        children: [
          Text(
            label,
            style: const TextStyle(
              color: AppTheme.textMuted,
              fontSize: 9,
              fontWeight: FontWeight.w800,
              letterSpacing: 0.5,
            ),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 3),
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(
              value,
              style: TextStyle(
                color: valueColor,
                fontSize: 11.5,
                fontWeight: FontWeight.bold,
              ),
              maxLines: 1,
              textAlign: TextAlign.center,
            ),
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────
// INTERACTIVE TRADE ORDER PLACEMENT MODAL
// ─────────────────────────────────────────────
class TradeOrderModal extends StatefulWidget {
  final String symbol;
  final double currentPrice;
  final String initialType; // 'BUY' or 'SELL'
  final String initialOrderType; // 'LIMIT' or 'SL-L'
  final bool initialIsPaper;
  final String targetPrice;
  final String stopLoss;
  final String? exchange;
  final bool isCircuitLocked;
  final String? circuitLockType;

  const TradeOrderModal({
    super.key,
    required this.symbol,
    required this.currentPrice,
    this.initialType = 'BUY',
    this.initialOrderType = 'LIMIT',
    this.initialIsPaper = false,
    this.targetPrice = '',
    this.stopLoss = '',
    this.exchange,
    this.isCircuitLocked = false,
    this.circuitLockType,
  });

  static void show(
    BuildContext context, {
    required String symbol,
    required double currentPrice,
    String initialType = 'BUY',
    String initialOrderType = 'LIMIT',
    bool initialIsPaper = false,
    String targetPrice = '',
    String stopLoss = '',
    String? exchange,
    bool isCircuitLocked = false,
    String? circuitLockType,
  }) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (context) => TradeOrderModal(
        symbol: symbol,
        currentPrice: currentPrice,
        initialType: initialType,
        initialOrderType: initialOrderType,
        initialIsPaper: initialIsPaper,
        targetPrice: targetPrice,
        stopLoss: stopLoss,
        exchange: exchange,
        isCircuitLocked: isCircuitLocked,
        circuitLockType: circuitLockType,
      ),
    );
  }

  @override
  State<TradeOrderModal> createState() => _TradeOrderModalState();
}

class _TradeOrderModalState extends State<TradeOrderModal> {
  late String _tradeType;
  late String _orderType;
  int _qty = 10;
  late TextEditingController _limitPriceController;
  late TextEditingController _triggerPriceController;
  late TextEditingController _targetController;
  late TextEditingController _stopLossController;
  late TextEditingController _qtyController;
  bool _isPaper = false;
  bool _autoTrailSl = false;
  bool _isSuccess = false;
  bool _isSubmitting = false;
  String? _errorMessage;
  final LocalAuthentication _localAuth = LocalAuthentication();

  String get _cleanSymbol => widget.symbol.replaceAll('.BO', '').replaceAll('.NS', '').trim().toUpperCase();
  String get _exchange => widget.exchange ?? ((widget.symbol.toUpperCase().endsWith('.BO') || RegExp(r'^\d{6}$').hasMatch(_cleanSymbol)) ? 'BSE' : 'NSE');

  @override
  void initState() {
    super.initState();
    _tradeType = widget.initialType;
    _orderType = widget.initialOrderType;
    _isPaper = widget.initialIsPaper;
    _limitPriceController = TextEditingController(text: widget.currentPrice.toStringAsFixed(2));
    final cleanSl = widget.stopLoss.replaceAll(RegExp(r'[^0-9.]'), '');
    _triggerPriceController = TextEditingController(text: cleanSl);
    _targetController = TextEditingController(text: widget.targetPrice.replaceAll(RegExp(r'[^0-9.]'), ''));
    _stopLossController = TextEditingController(text: cleanSl);
    _qtyController = TextEditingController(text: '$_qty');
  }

  @override
  void dispose() {
    _limitPriceController.dispose();
    _triggerPriceController.dispose();
    _targetController.dispose();
    _stopLossController.dispose();
    _qtyController.dispose();
    super.dispose();
  }

  double get _effectivePrice {
    if (_orderType == 'LIMIT' || _orderType == 'SL-L') {
      return double.tryParse(_limitPriceController.text.trim()) ?? widget.currentPrice;
    }
    return widget.currentPrice;
  }

  double get _effectiveSl {
    final parsed = double.tryParse(_stopLossController.text.trim());
    if (parsed != null && parsed > 0) return parsed;
    final widgetParsed = double.tryParse(widget.stopLoss.replaceAll(RegExp(r'[^0-9.]'), ''));
    if (widgetParsed != null && widgetParsed > 0) return widgetParsed;
    return _tradeType == 'BUY' ? _effectivePrice * 0.98 : _effectivePrice * 1.02;
  }

  double get _riskPerShare {
    final diff = (_effectivePrice - _effectiveSl).abs();
    return diff < 0.5 ? 0.5 : diff;
  }

  int get _safeRiskQuantity {
    if (_effectivePrice <= 0) return 1;
    final q = (2000.0 / _riskPerShare).floor();
    return q < 1 ? 1 : q;
  }

  int get _safeCapitalAtRisk {
    return (_safeRiskQuantity * _riskPerShare).round();
  }

  Future<void> _executeOrder() async {
    final user = SupabaseService().currentUser;
    if (user == null) {
      setState(() => _errorMessage = "Please sign in to execute trades.");
      return;
    }

    if (!_isPaper) {
      try {
        final canCheck = await _localAuth.canCheckBiometrics || await _localAuth.isDeviceSupported();
        if (!canCheck) {
          if (mounted) {
            setState(() => _errorMessage = "Device screen lock or biometrics must be enabled to authorize live broker orders.");
          }
          return;
        }
        final authed = await _localAuth.authenticate(
          localizedReason: 'Authorize Live $_tradeType order for $_cleanSymbol',
          options: const AuthenticationOptions(biometricOnly: false, stickyAuth: true),
        );
        if (!authed) {
          if (mounted) setState(() => _errorMessage = "Biometric verification cancelled.");
          return;
        }
      } catch (e) {
        debugPrint("Biometric verification failed: $e");
        if (mounted) {
          setState(() => _errorMessage = "Device authentication failed or is unavailable. Live order blocked.");
        }
        return;
      }
    }

    final triggerVal = _orderType == 'SL-L' ? double.tryParse(_triggerPriceController.text.trim()) : null;
    final targetVal = double.tryParse(_targetController.text.trim());
    final stopLossVal = double.tryParse(_stopLossController.text.trim());

    if (_orderType == 'SL-L') {
      if (triggerVal == null || triggerVal <= 0 || _effectivePrice <= 0) {
        setState(() => _errorMessage = "SL-L order requires both positive Trigger and Limit prices.");
        return;
      }
      if (_tradeType == 'SELL' && triggerVal < _effectivePrice) {
        setState(() => _errorMessage = "For SELL SL-L, Trigger Price must be ≥ Limit Price.");
        return;
      }
      if (_tradeType == 'BUY' && triggerVal > _effectivePrice) {
        setState(() => _errorMessage = "For BUY SL-L, Trigger Price must be ≤ Limit Price.");
        return;
      }
    }

    setState(() {
      _isSubmitting = true;
      _errorMessage = null;
    });

    final res = await ApiService().placeTradeOrder(
      userId: user.id,
      symbol: widget.symbol,
      action: _tradeType,
      orderType: _orderType,
      quantity: _qty,
      price: _effectivePrice,
      triggerPrice: triggerVal,
      targetPrice: targetVal,
      stopLossPrice: stopLossVal,
      createOcoBracket: _orderType != 'SL-L' &&
          targetVal != null &&
          targetVal > 0 &&
          stopLossVal != null &&
          stopLossVal > 0,
      isPaper: _isPaper,
      autoTrailSl: _orderType == 'SL-L' && _autoTrailSl,
    );

    if (mounted) {
      setState(() {
        _isSubmitting = false;
        if (res['success'] == true) {
          _isSuccess = true;
        } else {
          _errorMessage = res['error']?.toString() ?? "Failed to submit order.";
        }
      });
    }
  }

  String _formatIndian(double val) {
    final intPart = val.truncate().abs();
    final str = intPart.toString();
    if (str.length <= 3) return "${str}.${(val.abs() - intPart).toStringAsFixed(2).split('.').last}";
    final last3 = str.substring(str.length - 3);
    final rest = str.substring(0, str.length - 3);
    final formattedRest = rest.replaceAllMapped(
      RegExp(r'(\d)(?=(\d{2})+(?!\d))'),
      (Match m) => '${m[1]},',
    );
    final dec = ((val.abs() - intPart) * 100).round().toString().padLeft(2, '0');
    return '$formattedRest,$last3.$dec';
  }

  @override
  Widget build(BuildContext context) {
    final isBuy = _tradeType == 'BUY';
    final totalAmount = _qty * _effectivePrice;

    return Padding(
      padding: EdgeInsets.only(
        bottom: MediaQuery.of(context).viewInsets.bottom,
      ),
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.sizeOf(context).height * 0.90,
        ),
        child: ClipRRect(
          borderRadius: const BorderRadius.vertical(top: Radius.circular(28)),
          child: BackdropFilter(
            filter: ImageFilter.blur(sigmaX: 28, sigmaY: 28),
            child: Container(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 18),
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
              child: SafeArea(
                top: false,
                child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Center(
                child: Container(
                  width: 40,
                  height: 4,
                  decoration: BoxDecoration(
                    color: AppTheme.textMuted,
                    borderRadius: BorderRadius.circular(2),
                  ),
                ),
              ),
              const SizedBox(height: 16),

              // Header: Badge + Symbol + Close Button
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  Expanded(
                    child: Wrap(
                      crossAxisAlignment: WrapCrossAlignment.center,
                      spacing: 6,
                      runSpacing: 4,
                      children: [
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                          decoration: BoxDecoration(
                            color: (isBuy ? AppTheme.primaryEmerald : AppTheme.dangerRose).withOpacity(0.18),
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(
                              color: isBuy ? AppTheme.primaryEmerald : AppTheme.dangerRose,
                              width: 1.2,
                            ),
                          ),
                          child: Text(
                            "$_tradeType ORDER",
                            style: TextStyle(
                              color: isBuy ? AppTheme.primaryEmerald : AppTheme.dangerRose,
                              fontWeight: FontWeight.w900,
                              fontSize: 12,
                            ),
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                          decoration: BoxDecoration(
                            color: _exchange == 'BSE' ? const Color(0xFFF59E0B).withOpacity(0.15) : AppTheme.cyan.withOpacity(0.15),
                            borderRadius: BorderRadius.circular(4),
                            border: Border.all(color: _exchange == 'BSE' ? const Color(0xFFF59E0B) : AppTheme.cyan, width: 0.8),
                          ),
                          child: Text(
                            _exchange,
                            style: TextStyle(
                              color: _exchange == 'BSE' ? const Color(0xFFF59E0B) : AppTheme.cyan,
                              fontWeight: FontWeight.bold,
                              fontSize: 10,
                            ),
                          ),
                        ),
                        Text(
                          _cleanSymbol,
                          style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w900),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 6),
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      IconButton(
                        onPressed: () {
                          Navigator.of(context).pop();
                          Navigator.of(context).push(
                            MaterialPageRoute(
                              builder: (_) => BacktestScreen(initialSymbol: widget.symbol),
                            ),
                          );
                        },
                        icon: const Icon(Icons.science_outlined, color: AppTheme.cyan, size: 20),
                        tooltip: "Backtest Strategy",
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
              const SizedBox(height: 18),

              if (_isSuccess) ...[
                // Order Success Receipt (Matches Web Portal)
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    color: AppTheme.primaryEmerald.withOpacity(0.12),
                    borderRadius: BorderRadius.circular(18),
                    border: Border.all(color: AppTheme.primaryEmerald.withOpacity(0.4), width: 1.2),
                  ),
                  child: Column(
                    children: [
                      const Text("🎉", style: TextStyle(fontSize: 32)),
                      const SizedBox(height: 8),
                      Text(
                        _isPaper ? "Paper Sandbox Executed!" : "Order Executed via Connected Broker!",
                        textAlign: TextAlign.center,
                        style: const TextStyle(color: AppTheme.primaryEmerald, fontWeight: FontWeight.w900, fontSize: 15),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        "Placed $_tradeType ($_orderType) order for $_qty shares of ${widget.symbol} at ₹${_effectivePrice.toStringAsFixed(2)} (Total: ₹${_formatIndian(totalAmount)}).",
                        textAlign: TextAlign.center,
                        style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12, height: 1.5),
                      ),
                      const SizedBox(height: 12),
                      Text(
                        _isPaper
                            ? "🧪 Simulated Paper Fill (NSE STT/Slippage Applied)"
                            : "📱 Execution Receipt sent to @StokVigilAi_bot on Telegram",
                        textAlign: TextAlign.center,
                        style: const TextStyle(color: AppTheme.cyan, fontSize: 11, fontWeight: FontWeight.w800),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 18),
                Container(
                  width: double.infinity,
                  height: 48,
                  decoration: BoxDecoration(
                    gradient: AppTheme.logoGradient,
                    borderRadius: BorderRadius.circular(14),
                    boxShadow: const [
                      BoxShadow(color: Color(0x4DF97316), blurRadius: 12, offset: Offset(0, 4)),
                    ],
                  ),
                  child: ElevatedButton(
                    style: ElevatedButton.styleFrom(
                      backgroundColor: Colors.transparent,
                      shadowColor: Colors.transparent,
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                      padding: EdgeInsets.zero,
                    ),
                    onPressed: () => Navigator.of(context).pop(),
                    child: const Text("Done", style: TextStyle(color: Colors.white, fontWeight: FontWeight.w900, fontSize: 14)),
                  ),
                ),
              ] else ...[
                if (widget.isCircuitLocked) ...[
                  Container(
                    width: double.infinity,
                    margin: const EdgeInsets.only(bottom: 12),
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: AppTheme.dangerRose.withOpacity(0.12),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: AppTheme.dangerRose.withOpacity(0.5)),
                    ),
                    child: Row(
                      children: [
                        const Text("🛑", style: TextStyle(fontSize: 16)),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            "Circuit Limit Freeze (${widget.circuitLockType?.replaceAll('_', ' ') ?? 'CIRCUIT LOCKED'}): Trading restricted by exchange price band limits.",
                            style: const TextStyle(color: AppTheme.dangerRose, fontSize: 11, fontWeight: FontWeight.bold),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                // Live Demat vs Paper Sandbox Switcher
                Container(
                  margin: const EdgeInsets.only(bottom: 10),
                  decoration: BoxDecoration(
                    color: const Color(0xFF161311),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: AppTheme.cardBorder),
                  ),
                  padding: const EdgeInsets.all(3),
                  child: Row(
                    children: [
                      Expanded(
                        child: GestureDetector(
                          onTap: () => setState(() => _isPaper = false),
                          child: Container(
                            padding: const EdgeInsets.symmetric(vertical: 7),
                            decoration: BoxDecoration(
                              color: !_isPaper ? AppTheme.cyan.withOpacity(0.18) : Colors.transparent,
                              borderRadius: BorderRadius.circular(8),
                            ),
                            alignment: Alignment.center,
                            child: Text(
                              "⚡ Live Demat",
                              style: TextStyle(
                                color: !_isPaper ? AppTheme.cyan : AppTheme.textSecondary,
                                fontWeight: FontWeight.w800,
                                fontSize: 11.5,
                              ),
                            ),
                          ),
                        ),
                      ),
                      Expanded(
                        child: GestureDetector(
                          onTap: () => setState(() => _isPaper = true),
                          child: Container(
                            padding: const EdgeInsets.symmetric(vertical: 7),
                            decoration: BoxDecoration(
                              color: _isPaper ? const Color(0xFFFACC15).withOpacity(0.24) : Colors.transparent,
                              borderRadius: BorderRadius.circular(8),
                            ),
                            alignment: Alignment.center,
                            child: Text(
                              "🧪 Paper Sandbox",
                              style: TextStyle(
                                color: _isPaper ? const Color(0xFFFDE68A) : AppTheme.textSecondary,
                                fontWeight: FontWeight.w800,
                                fontSize: 11.5,
                              ),
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),

                // BUY / SELL Segmented Switcher
                Container(
                  decoration: BoxDecoration(
                    color: const Color(0xFF161311),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: AppTheme.cardBorder),
                  ),
                  padding: const EdgeInsets.all(3),
                  child: Row(
                    children: [
                      Expanded(
                        child: GestureDetector(
                          onTap: () => setState(() => _tradeType = 'BUY'),
                          child: Container(
                            padding: const EdgeInsets.symmetric(vertical: 9),
                            decoration: BoxDecoration(
                              color: isBuy ? AppTheme.primaryEmerald : Colors.transparent,
                              borderRadius: BorderRadius.circular(9),
                            ),
                            alignment: Alignment.center,
                            child: Text(
                              "BUY",
                              style: TextStyle(
                                color: isBuy ? Colors.black : AppTheme.textSecondary,
                                fontWeight: FontWeight.w900,
                                fontSize: 13,
                              ),
                            ),
                          ),
                        ),
                      ),
                      Expanded(
                        child: GestureDetector(
                          onTap: () => setState(() => _tradeType = 'SELL'),
                          child: Container(
                            padding: const EdgeInsets.symmetric(vertical: 9),
                            decoration: BoxDecoration(
                              color: !isBuy ? AppTheme.dangerRose : Colors.transparent,
                              borderRadius: BorderRadius.circular(9),
                            ),
                            alignment: Alignment.center,
                            child: Text(
                              "SELL",
                              style: TextStyle(
                                color: !isBuy ? Colors.white : AppTheme.textSecondary,
                                fontWeight: FontWeight.w900,
                                fontSize: 13,
                              ),
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                if (!isBuy) ...[
                  const SizedBox(height: 10),
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: const Color(0xFFF59E0B).withOpacity(0.12),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: const Color(0xFFF59E0B).withOpacity(0.4)),
                    ),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: const [
                        Text("⚠️", style: TextStyle(fontSize: 13)),
                        SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            "SEBI MIS Notice: If unheld in Demat, this order executes as an Intraday Margin Short and must be squared off before 03:15 PM IST to prevent broker auto-squareoff or auction penalties.",
                            style: TextStyle(
                              color: Color(0xFFFCD34D),
                              fontSize: 10.5,
                              fontWeight: FontWeight.w600,
                              height: 1.35,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 14),

                // LIMIT / SL-L / MARKET Order Type Selector
                Row(
                  children: [
                    for (final type in ['LIMIT', 'SL-L', 'MARKET']) ...[
                      Expanded(
                        child: GestureDetector(
                          onTap: () => setState(() => _orderType = type),
                          child: Container(
                            margin: EdgeInsets.only(right: type == 'MARKET' ? 0 : 6),
                            padding: const EdgeInsets.symmetric(vertical: 9),
                            decoration: BoxDecoration(
                              color: _orderType == type ? AppTheme.cyan.withOpacity(0.16) : const Color(0xFF161311),
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(
                                color: _orderType == type ? AppTheme.cyan : AppTheme.cardBorder,
                                width: 1.4,
                              ),
                            ),
                            alignment: Alignment.center,
                            child: Text(
                              type == 'SL-L' ? 'SL-L (TRIGGER)' : type,
                              style: TextStyle(
                                color: _orderType == type ? AppTheme.cyan : AppTheme.textSecondary,
                                fontWeight: FontWeight.w800,
                                fontSize: 11,
                              ),
                            ),
                          ),
                        ),
                      ),
                    ],
                  ],
                ),
                const SizedBox(height: 12),

                // Dynamic Explanation Card & Custom Limit / SL-L Inputs
                if (_orderType == 'LIMIT' || _orderType == 'SL-L') ...[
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
                            Flexible(
                              child: Text(
                                _orderType == 'SL-L' ? "SL-L LIMIT PROTECTION PRICE (₹)" : "CUSTOM LIMIT PRICE (₹)",
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(color: AppTheme.cyan, fontSize: 10, fontWeight: FontWeight.w900),
                              ),
                            ),
                            const SizedBox(width: 8),
                            Text(
                              "LTP: ₹${widget.currentPrice.toStringAsFixed(2)}",
                              style: const TextStyle(
                                color: AppTheme.textMuted,
                                fontSize: 10,
                                fontWeight: FontWeight.w700,
                                fontFeatures: [FontFeature.tabularFigures()],
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 12),
                          decoration: BoxDecoration(
                            color: const Color(0xFF141210),
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(color: AppTheme.borderCyan),
                          ),
                          child: TextField(
                            controller: _limitPriceController,
                            keyboardType: const TextInputType.numberWithOptions(decimal: true),
                            style: const TextStyle(color: AppTheme.cyan, fontSize: 16, fontWeight: FontWeight.w900),
                            decoration: const InputDecoration(border: InputBorder.none),
                            onChanged: (_) => setState(() {}),
                          ),
                        ),
                        if (_orderType == 'SL-L') ...[
                          const SizedBox(height: 12),
                          const Text(
                            "STOP-LOSS TRIGGER PRICE (₹)",
                            style: TextStyle(color: Color(0xFFF59E0B), fontSize: 10, fontWeight: FontWeight.w900),
                          ),
                          const SizedBox(height: 6),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 12),
                            decoration: BoxDecoration(
                              color: const Color(0xFF141210),
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(color: const Color(0xFFF59E0B).withOpacity(0.5)),
                            ),
                            child: TextField(
                              controller: _triggerPriceController,
                              keyboardType: const TextInputType.numberWithOptions(decimal: true),
                              style: const TextStyle(color: Color(0xFFFCD34D), fontSize: 15, fontWeight: FontWeight.w900),
                              decoration: const InputDecoration(
                                border: InputBorder.none,
                                hintText: "Enter trigger price",
                                hintStyle: TextStyle(color: AppTheme.textMuted, fontSize: 12),
                              ),
                              onChanged: (_) => setState(() {}),
                            ),
                          ),
                          const SizedBox(height: 10),
                          Row(
                            children: [
                              Checkbox(
                                value: _autoTrailSl,
                                activeColor: AppTheme.emerald,
                                onChanged: (v) => setState(() => _autoTrailSl = v ?? false),
                              ),
                              const Expanded(
                                child: Text(
                                  "🛡️ Server Auto-Trail SL-L (Upward ATR ratchet while preserving SEBI Stop-Limit protection)",
                                  style: TextStyle(color: AppTheme.textSecondary, fontSize: 10.5, fontWeight: FontWeight.w700),
                                ),
                              ),
                            ],
                          ),
                        ],
                        const SizedBox(height: 8),
                        Container(
                          padding: const EdgeInsets.all(8),
                          decoration: BoxDecoration(
                            color: AppTheme.cyan.withOpacity(0.06),
                            borderRadius: BorderRadius.circular(8),
                          ),
                          child: Text(
                            _orderType == 'SL-L'
                                ? "🛡️ SEBI Compliant SL-L: Uses bounded Limit protection at Trigger (Stop-Loss Market / SL-M is disabled)."
                                : "💡 Limit Order: Sets maximum/minimum acceptable price (₹${_limitPriceController.text.isEmpty ? widget.currentPrice.toStringAsFixed(2) : _limitPriceController.text}).",
                            style: const TextStyle(color: AppTheme.textSecondary, fontSize: 10.5, height: 1.4),
                          ),
                        ),
                      ],
                    ),
                  ),
                ] else ...[
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: AppTheme.cyan.withOpacity(0.06),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: AppTheme.borderCyan.withOpacity(0.6), style: BorderStyle.solid),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text("⚡ What is a Market Order?", style: TextStyle(color: AppTheme.cyan, fontSize: 11, fontWeight: FontWeight.w900)),
                        const SizedBox(height: 4),
                        Text(
                          "Executes immediately at the best available current market price (LTP: ₹${widget.currentPrice.toStringAsFixed(2)}). Guarantees instant execution.",
                          style: const TextStyle(color: AppTheme.textSecondary, fontSize: 10.5, height: 1.4),
                        ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 14),

                if (widget.currentPrice > 0) ...[
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                    decoration: BoxDecoration(
                      color: AppTheme.emerald.withOpacity(0.06),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: AppTheme.emerald.withOpacity(0.4)),
                    ),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text(
                                "🛡️ 1% CAPITAL RISK RULE",
                                style: TextStyle(
                                  color: AppTheme.emerald,
                                  fontSize: 10,
                                  fontWeight: FontWeight.w900,
                                  letterSpacing: 0.5,
                                ),
                              ),
                              const SizedBox(height: 2),
                              Text(
                                "Max Risk: ₹$_safeCapitalAtRisk (at ₹${_effectiveSl.toStringAsFixed(2)} SL)",
                                style: const TextStyle(color: AppTheme.textSecondary, fontSize: 10),
                              ),
                            ],
                          ),
                        ),
                        GestureDetector(
                          onTap: () {
                            setState(() {
                              _qty = _safeRiskQuantity;
                              _qtyController.text = '$_qty';
                            });
                          },
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                            decoration: BoxDecoration(
                              color: AppTheme.emerald.withOpacity(0.15),
                              borderRadius: BorderRadius.circular(8),
                              border: Border.all(color: AppTheme.emerald.withOpacity(0.6)),
                            ),
                            child: Text(
                              "⚡ Apply: $_safeRiskQuantity Qty",
                              style: const TextStyle(
                                color: AppTheme.emerald,
                                fontSize: 10.5,
                                fontWeight: FontWeight.w900,
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                ],

                // Quantity Stepper Control
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: const Color(0xFF161311),
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: AppTheme.cardBorder),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        "QUANTITY (SHARES)",
                        style: TextStyle(color: AppTheme.textMuted, fontSize: 10, fontWeight: FontWeight.w800, letterSpacing: 0.5),
                      ),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          GestureDetector(
                            onTap: _qty > 1 ? () {
                              setState(() {
                                _qty--;
                                _qtyController.text = '$_qty';
                              });
                            } : null,
                            child: Container(
                              width: 40,
                              height: 40,
                              decoration: BoxDecoration(
                                color: AppTheme.cyan.withOpacity(0.1),
                                borderRadius: BorderRadius.circular(10),
                                border: Border.all(color: AppTheme.borderCyan),
                              ),
                              alignment: Alignment.center,
                              child: const Text("-", style: TextStyle(color: AppTheme.cyan, fontSize: 22, fontWeight: FontWeight.w900)),
                            ),
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Container(
                              height: 40,
                              decoration: BoxDecoration(
                                color: const Color(0xFF141210),
                                borderRadius: BorderRadius.circular(10),
                                border: Border.all(color: AppTheme.borderCyan),
                              ),
                              child: TextField(
                                controller: _qtyController,
                                textAlign: TextAlign.center,
                                keyboardType: TextInputType.number,
                                style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w900),
                                decoration: const InputDecoration(border: InputBorder.none, contentPadding: EdgeInsets.only(bottom: 8)),
                                onChanged: (val) {
                                  final parsed = int.tryParse(val.trim());
                                  if (parsed != null && parsed > 0) {
                                    setState(() => _qty = parsed);
                                  }
                                },
                              ),
                            ),
                          ),
                          const SizedBox(width: 8),
                          GestureDetector(
                            onTap: () {
                              setState(() {
                                _qty++;
                                _qtyController.text = '$_qty';
                              });
                            },
                            child: Container(
                              width: 40,
                              height: 40,
                              decoration: BoxDecoration(
                                color: AppTheme.cyan.withOpacity(0.1),
                                borderRadius: BorderRadius.circular(10),
                                border: Border.all(color: AppTheme.borderCyan),
                              ),
                              alignment: Alignment.center,
                              child: const Text("+", style: TextStyle(color: AppTheme.cyan, fontSize: 22, fontWeight: FontWeight.w900)),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 14),

                // Financial Breakdown & Auto Risk Bracket Order
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: const Color(0xFF161311),
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: AppTheme.cardBorder),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          const Text("Execution Price:", style: TextStyle(color: AppTheme.textSecondary, fontSize: 11.5)),
                          Text("₹${_effectivePrice.toStringAsFixed(2)}", style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w900)),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          const Text("Total Order Value:", style: TextStyle(color: AppTheme.textSecondary, fontSize: 11.5)),
                          Text("₹${_formatIndian(totalAmount)}", style: const TextStyle(color: AppTheme.cyan, fontSize: 13, fontWeight: FontWeight.w900)),
                        ],
                      ),
                      const SizedBox(height: 10),
                      const Divider(color: AppTheme.cardBorder, height: 1),
                      const SizedBox(height: 10),

                      const Text(
                        "🛡️ AUTO RISK MANAGEMENT (BRACKET ORDER)",
                        style: TextStyle(color: AppTheme.textMuted, fontSize: 9.5, fontWeight: FontWeight.w900, letterSpacing: 0.5),
                      ),
                      const SizedBox(height: 8),

                      Row(
                        children: [
                          // Target Input
                          Expanded(
                            child: Container(
                              padding: const EdgeInsets.all(8),
                              decoration: BoxDecoration(
                                color: AppTheme.primaryEmerald.withOpacity(0.06),
                                borderRadius: BorderRadius.circular(10),
                                border: Border.all(color: AppTheme.primaryEmerald.withOpacity(0.3)),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  const Text("🎯 TARGET (₹)", style: TextStyle(color: AppTheme.primaryEmerald, fontSize: 9.5, fontWeight: FontWeight.w900)),
                                  const SizedBox(height: 4),
                                  Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 6),
                                    decoration: BoxDecoration(
                                      color: const Color(0xFF141210),
                                      borderRadius: BorderRadius.circular(6),
                                      border: Border.all(color: AppTheme.primaryEmerald.withOpacity(0.4)),
                                    ),
                                    child: TextField(
                                      controller: _targetController,
                                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                      style: const TextStyle(color: AppTheme.primaryEmerald, fontSize: 12, fontWeight: FontWeight.w900),
                                      decoration: const InputDecoration(
                                        border: InputBorder.none,
                                        isDense: true,
                                        hintText: 'Optional',
                                        hintStyle: TextStyle(color: AppTheme.textMuted, fontSize: 11),
                                        contentPadding: EdgeInsets.symmetric(vertical: 4),
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                          const SizedBox(width: 8),

                          // Stop Loss Input
                          Expanded(
                            child: Container(
                              padding: const EdgeInsets.all(8),
                              decoration: BoxDecoration(
                                color: AppTheme.dangerRose.withOpacity(0.06),
                                borderRadius: BorderRadius.circular(10),
                                border: Border.all(color: AppTheme.dangerRose.withOpacity(0.3)),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  const Text("🛡️ STOP LOSS (₹)", style: TextStyle(color: AppTheme.dangerRose, fontSize: 9.5, fontWeight: FontWeight.w900)),
                                  const SizedBox(height: 4),
                                  Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 6),
                                    decoration: BoxDecoration(
                                      color: const Color(0xFF141210),
                                      borderRadius: BorderRadius.circular(6),
                                      border: Border.all(color: AppTheme.dangerRose.withOpacity(0.4)),
                                    ),
                                    child: TextField(
                                      controller: _stopLossController,
                                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                      style: const TextStyle(color: AppTheme.dangerRose, fontSize: 12, fontWeight: FontWeight.w900),
                                      decoration: const InputDecoration(
                                        border: InputBorder.none,
                                        isDense: true,
                                        hintText: 'Optional',
                                        hintStyle: TextStyle(color: AppTheme.textMuted, fontSize: 11),
                                        contentPadding: EdgeInsets.symmetric(vertical: 4),
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                if (_errorMessage != null) ...[
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(10),
                    margin: const EdgeInsets.only(top: 14),
                    decoration: BoxDecoration(
                      color: AppTheme.dangerRose.withOpacity(0.12),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: AppTheme.dangerRose.withOpacity(0.4)),
                    ),
                    child: Row(
                      children: [
                        const Icon(Icons.error_outline, color: AppTheme.dangerRose, size: 16),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            _errorMessage!,
                            style: const TextStyle(color: AppTheme.dangerRose, fontSize: 11, fontWeight: FontWeight.bold),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 18),

                // Confirm & Send CTA Button (Matches User Screenshot)
                Container(
                  width: double.infinity,
                  height: 52,
                  decoration: BoxDecoration(
                    gradient: const LinearGradient(
                      colors: [
                        Color(0xFFF97316), // Vibrant Cyan
                        Color(0xFFF97316), // Sky Blue
                        Color(0xFFFACC15), // Indigo
                        Color(0xFFFACC15), // Violet Purple
                      ],
                      begin: Alignment.centerLeft,
                      end: Alignment.centerRight,
                    ),
                    borderRadius: BorderRadius.circular(16),
                    boxShadow: const [
                      BoxShadow(
                        color: Color(0x66F97316),
                        blurRadius: 16,
                        offset: Offset(0, 4),
                      ),
                    ],
                  ),
                  child: Builder(
                    builder: (context) {
                      final isCircuitBlocked = widget.isCircuitLocked && ((_tradeType == 'BUY' && widget.circuitLockType == 'UPPER_CIRCUIT') || (_tradeType == 'SELL' && widget.circuitLockType == 'LOWER_CIRCUIT'));
                      final isInvalidLimit = (_orderType == 'LIMIT' || _orderType == 'SL-L') && (double.tryParse(_limitPriceController.text.trim()) ?? 0.0) <= 0.0;
                      final isInvalidTrigger = _orderType == 'SL-L' && (double.tryParse(_triggerPriceController.text.trim()) ?? 0.0) <= 0.0;
                      return ElevatedButton(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: Colors.transparent,
                          shadowColor: Colors.transparent,
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                          padding: EdgeInsets.zero,
                        ),
                        onPressed: (_isSubmitting || isInvalidLimit || isInvalidTrigger || isCircuitBlocked) ? null : _executeOrder,
                        child: _isSubmitting
                            ? Row(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  const SizedBox(
                                    width: 18,
                                    height: 18,
                                    child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
                                  ),
                                  const SizedBox(width: 10),
                                  Text(
                                    _isPaper ? "🧪 Executing Paper Order…" : "⚡ Submitting Live Order…",
                                    style: const TextStyle(
                                      color: Colors.white,
                                      fontWeight: FontWeight.w900,
                                      fontSize: 14,
                                    ),
                                  ),
                                ],
                              )
                            : Text(
                                isCircuitBlocked
                                    ? "⚠️ ${widget.circuitLockType?.replaceAll('_', ' ')} (Order Blocked)"
                                    : (isInvalidTrigger
                                        ? "⚠️ Enter a Valid SL Trigger Price"
                                        : (isInvalidLimit
                                            ? "⚠️ Enter a Valid Limit Price"
                                            : (_isPaper ? "🧪 Execute Paper $_tradeType →" : "⚡ Confirm $_tradeType & Send Live Order →"))),
                                style: TextStyle(
                                  color: isCircuitBlocked ? AppTheme.dangerRose : Colors.white,
                                  fontWeight: FontWeight.w900,
                                  fontSize: 14,
                                  letterSpacing: -0.2,
                                  shadows: const [Shadow(color: Color(0x55000000), blurRadius: 4)],
                                ),
                              ),
                      );
                    },
                  ),
                ),
              ],
            ],
          ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────
// VISUAL 4-PILLAR CONFLUENCE RADAR CHART
// ─────────────────────────────────────────────
class ConfluenceRadarChart extends StatelessWidget {
  final Map<String, int> factors;
  final double size;
  final bool showLabels;

  const ConfluenceRadarChart({
    super.key,
    required this.factors,
    this.size = 170,
    this.showLabels = true,
  });

  @override
  Widget build(BuildContext context) {
    final t = (factors['technicals'] ?? 0).clamp(0, 100).toInt();
    final fl = (factors['flow'] ?? 0).clamp(0, 100).toInt();
    final fo = (factors['forensics'] ?? 0).clamp(0, 100).toInt();
    final c = (factors['catalysts'] ?? 0).clamp(0, 100).toInt();

    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        CustomPaint(
          size: Size(size, size),
          painter: _RadarChartPainter(t: t, fl: fl, fo: fo, c: c),
        ),
        if (showLabels) ...[
          const SizedBox(height: 8),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Wrap(
              spacing: 6,
              runSpacing: 4,
              alignment: WrapAlignment.center,
              children: [
                _buildPill('Tech', t, AppTheme.cyan),
                _buildPill('Flow', fl, AppTheme.primaryEmerald),
                _buildPill('Forensic', fo, const Color(0xFF3B82F6)),
                _buildPill('Catalyst', c, AppTheme.warningAmber),
              ],
            ),
          ),
        ],
      ],
    );
  }

  Widget _buildPill(String label, int val, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2.5),
      decoration: BoxDecoration(
        color: color.withOpacity(0.12),
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: color.withOpacity(0.3)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(width: 5, height: 5, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
          const SizedBox(width: 4),
          Text('$label $val', style: TextStyle(color: color, fontSize: 9.5, fontWeight: FontWeight.bold)),
        ],
      ),
    );
  }
}

class _RadarChartPainter extends CustomPainter {
  final int t, fl, fo, c;
  _RadarChartPainter({required this.t, required this.fl, required this.fo, required this.c});

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = size.width * 0.38;

    final gridPaint = Paint()
      ..color = Colors.white.withOpacity(0.08)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.0;

    final axisPaint = Paint()
      ..color = Colors.white.withOpacity(0.12)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.0;

    // Concentric grid diamonds (25%, 50%, 75%, 100%)
    for (final lvl in [0.25, 0.5, 0.75, 1.0]) {
      final r = radius * lvl;
      final gridPath = Path()
        ..moveTo(center.dx, center.dy - r)
        ..lineTo(center.dx + r, center.dy)
        ..lineTo(center.dx, center.dy + r)
        ..lineTo(center.dx - r, center.dy)
        ..close();
      canvas.drawPath(gridPath, gridPaint);
    }

    // Crosshairs
    canvas.drawLine(Offset(center.dx, center.dy - radius), Offset(center.dx, center.dy + radius), axisPaint);
    canvas.drawLine(Offset(center.dx - radius, center.dy), Offset(center.dx + radius, center.dy), axisPaint);

    // Value Polygon
    final pTop = Offset(center.dx, center.dy - (radius * (t / 100.0)));
    final pRight = Offset(center.dx + (radius * (fl / 100.0)), center.dy);
    final pBottom = Offset(center.dx, center.dy + (radius * (fo / 100.0)));
    final pLeft = Offset(center.dx - (radius * (c / 100.0)), center.dy);

    final polyPath = Path()
      ..moveTo(pTop.dx, pTop.dy)
      ..lineTo(pRight.dx, pRight.dy)
      ..lineTo(pBottom.dx, pBottom.dy)
      ..lineTo(pLeft.dx, pLeft.dy)
      ..close();

    final fillPaint = Paint()
      ..color = AppTheme.cyan.withOpacity(0.25)
      ..style = PaintingStyle.fill;
    canvas.drawPath(polyPath, fillPaint);

    final strokePaint = Paint()
      ..color = AppTheme.cyan
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.0;
    canvas.drawPath(polyPath, strokePaint);

    // Dots
    final dotPaint = Paint()..color = AppTheme.cyan;
    for (final pt in [pTop, pRight, pBottom, pLeft]) {
      canvas.drawCircle(pt, 3.5, dotPaint);
    }
  }

  @override
  bool shouldRepaint(covariant _RadarChartPainter oldDelegate) =>
      oldDelegate.t != t || oldDelegate.fl != fl || oldDelegate.fo != fo || oldDelegate.c != c;
}
