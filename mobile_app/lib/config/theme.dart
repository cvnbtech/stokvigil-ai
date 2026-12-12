import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

class AppTheme {
  // Smoked Amber & Gold Liquid Glass Theme (True Optical Glass Tokens)
  static const Color darkBackground = Color(0xFF0D0B0A);
  static const Color darkBackgroundDeep = Color(0xFF1A1512);
  static const Color cardBackground = Color(0x4A221D19); // Translucent smoked glass
  static const Color cardBackground2 = Color(0x18FFF8EE); // Subtle frosted inner wash
  static const Color glassShell = Color(0x421E1A16);
  static const Color glassTile = Color(0x16FFF8EE);
  static const Color cardBorder = Color(0x3DFFF4E4); // Luminous frosted border
  static const Color rimSpecular = Color(0x73FFFAF0); // Bright top-left specular rim

  static const Color borderCyan = Color(0x6BF97316); // Warm Amber border
  static const Color borderViolet = Color(0x5CFACC15); // Champagne Gold border
  static const Color borderAmber = borderCyan;
  static const Color borderGold = borderViolet;

  static const Color cyan = Color(0xFFF97316); // Primary Warm Amber (alias preserved)
  static const Color primaryCyan = cyan;
  static const Color primaryAmber = cyan;
  static const Color amberPrimary = cyan;
  static const Color violet = Color(0xFFFACC15); // Champagne Gold (alias preserved)
  static const Color gold = violet;
  static const Color goldPrimary = violet;

  static const Color primaryEmerald = Color(0xFF34D399);
  static const Color emerald = primaryEmerald;
  static const Color dangerRose = Color(0xFFFB7185);
  static const Color rose = dangerRose;
  static const Color secondaryAmber = Color(0xFFF59E0B);
  static const Color warningAmber = Color(0xFFF59E0B);
  static const Color amber = warningAmber;

  static const Color textPrimary = Color(0xFFFAF7F2);
  static const Color inkDark = Color(0xFF0E0D0C);
  static const Color dialogBackground = Color(0xF2181513);
  static const Color textSecondary = Color(0xFFC4BCB2);
  static const Color textMuted = Color(0xFF9F968C);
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
