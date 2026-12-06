import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

class AppTheme {
  // Smoked Amber & Gold Liquid Glass Theme (Single Unified Design System)
  static const Color darkBackground = Color(0xFF0E0D0C);
  static const Color darkBackgroundDeep = Color(0xFF161412);
  static const Color cardBackground = Color(0x9E181513); // Smoked translucent charcoal glass
  static const Color cardBackground2 = Color(0x12FFFFFF); // Subtle inner frosted tile
  static const Color glassShell = Color(0x8F181513);
  static const Color glassTile = Color(0x0EFFFFFF);
  static const Color cardBorder = Color(0x24FFF0DC); // rgba(255,240,220,0.14)
  static const Color rimSpecular = Color(0x4DFFF0DC); // Top-left warm ivory specular rim

  static const Color borderCyan = Color(0x6BF97316); // Warm Amber border
  static const Color borderViolet = Color(0x5CFACC15); // Champagne Gold border
  static const Color borderAmber = borderCyan;
  static const Color borderGold = borderViolet;

  static const Color cyan = Color(0xFFF97316); // Primary Warm Amber (alias preserved)
  static const Color primaryCyan = cyan;
  static const Color primaryAmber = cyan;
  static const Color violet = Color(0xFFFACC15); // Champagne Gold (alias preserved)
  static const Color gold = violet;

  static const Color primaryEmerald = Color(0xFF34D399);
  static const Color emerald = primaryEmerald;
  static const Color dangerRose = Color(0xFFFB7185);
  static const Color rose = dangerRose;
  static const Color secondaryAmber = Color(0xFFF59E0B);
  static const Color warningAmber = Color(0xFFF59E0B);
  static const Color amber = warningAmber;

  static const Color textPrimary = Color(0xFFFAF7F2);
  static const Color textSecondary = Color(0xFFB8B0A6);
  static const Color textMuted = Color(0xFF837B72);
  static const Color surfaceDark = Color(0xFF27221E);

  // Gradients
  static const LinearGradient primaryGradient = LinearGradient(
    colors: [Color(0xFFFACC15), Color(0xFFF97316), Color(0xFFDC2626)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static const LinearGradient heroVaultGradient = primaryGradient;

  static const LinearGradient logoGradient = LinearGradient(
    colors: [Color(0xFFFACC15), Color(0xFFF97316), Color(0xFFFB7185)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static const LinearGradient cardGradient = LinearGradient(
    colors: [Color(0xB81E1A16), Color(0x9E12100E)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static ThemeData get darkTheme {
    return ThemeData(
      brightness: Brightness.dark,
      scaffoldBackgroundColor: darkBackground,
      primaryColor: primaryAmber,
      colorScheme: const ColorScheme.dark(
        primary: primaryAmber,
        secondary: gold,
        surface: Color(0xFF181513),
        error: dangerRose,
      ),
      textTheme: GoogleFonts.interTextTheme(ThemeData.dark().textTheme).copyWith(
        displayLarge: const TextStyle(color: textPrimary, fontWeight: FontWeight.w900),
        titleLarge: const TextStyle(color: textPrimary, fontWeight: FontWeight.w800),
        bodyLarge: const TextStyle(color: textPrimary),
        bodyMedium: const TextStyle(color: textSecondary),
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: Colors.transparent,
        elevation: 0,
        centerTitle: false,
        iconTheme: IconThemeData(color: textPrimary),
      ),
      cardTheme: CardTheme(
        color: cardBackground,
        elevation: 0,
        shape: RoundedRectangleBorder(
          side: const BorderSide(color: cardBorder, width: 1),
          borderRadius: BorderRadius.circular(22),
        ),
      ),
      bottomNavigationBarTheme: const BottomNavigationBarThemeData(
        backgroundColor: Colors.transparent,
        selectedItemColor: primaryAmber,
        unselectedItemColor: textSecondary,
        type: BottomNavigationBarType.fixed,
        elevation: 0,
      ),
    );
  }
}
