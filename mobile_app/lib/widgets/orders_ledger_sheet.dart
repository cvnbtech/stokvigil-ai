import 'package:flutter/material.dart';
import '../config/theme.dart';
import '../services/api_service.dart';
import '../services/supabase_service.dart';

class OrdersLedgerSheet extends StatefulWidget {
  const OrdersLedgerSheet({super.key});

  static Future<void> show(BuildContext context) {
    return showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => const OrdersLedgerSheet(),
    );
  }

  @override
  State<OrdersLedgerSheet> createState() => _OrdersLedgerSheetState();
}

class _OrdersLedgerSheetState extends State<OrdersLedgerSheet> {
  List<Map<String, dynamic>> _orders = [];
  Map<String, dynamic>? _paperPortfolio;
  bool _loading = true;
  String _filter = 'ALL';

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh() async {
    final user = SupabaseService().currentUser;
    if (user == null) {
      if (mounted) setState(() => _loading = false);
      return;
    }
    setState(() => _loading = true);
    final results = await Future.wait([
      ApiService().fetchOrders(user.id),
      ApiService().fetchPaperPortfolio(user.id),
    ]);
    if (!mounted) return;
    setState(() {
      _orders = List<Map<String, dynamic>>.from(results[0] as List? ?? []);
      _paperPortfolio = results[1] as Map<String, dynamic>?;
      _loading = false;
    });
  }

  Future<void> _cancelOrder(String orderId) async {
    final user = SupabaseService().currentUser;
    if (user == null) return;
    final ok = await ApiService().cancelOrder(userId: user.id, orderId: orderId);
    if (ok) await _refresh();
  }

  Future<void> _resetPaper() async {
    final user = SupabaseService().currentUser;
    if (user == null) return;
    final ok = await ApiService().resetPaperPortfolio(user.id);
    if (ok) await _refresh();
  }

  @override
  Widget build(BuildContext context) {
    final filtered = _orders.where((o) {
      if (_filter == 'LIVE') return o['is_paper'] != true;
      if (_filter == 'PAPER') return o['is_paper'] == true;
      return true;
    }).toList();

    return DraggableScrollableSheet(
      initialChildSize: 0.78,
      minChildSize: 0.5,
      maxChildSize: 0.94,
      builder: (context, scrollController) => Container(
        padding: const EdgeInsets.fromLTRB(18, 14, 18, 20),
        decoration: const BoxDecoration(
          color: AppTheme.cardBackground,
          borderRadius: BorderRadius.vertical(top: Radius.circular(26)),
          border: Border(
            top: BorderSide(color: AppTheme.borderCyan, width: 1.2),
            left: BorderSide(color: AppTheme.cardBorder, width: 1),
            right: BorderSide(color: AppTheme.cardBorder, width: 1),
          ),
        ),
        child: Column(
          children: [
            Container(
              width: 42,
              height: 4,
              decoration: BoxDecoration(color: AppTheme.textMuted, borderRadius: BorderRadius.circular(2)),
            ),
            const SizedBox(height: 14),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text(
                  "Orders & Paper OMS",
                  style: TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w900),
                ),
                Row(
                  children: [
                    IconButton(
                      onPressed: _refresh,
                      icon: const Icon(Icons.refresh, color: AppTheme.cyan, size: 20),
                    ),
                    TextButton(
                      onPressed: _resetPaper,
                      child: const Text(
                        "Reset ₹2L",
                        style: TextStyle(color: Color(0xFFF59E0B), fontSize: 11, fontWeight: FontWeight.w800),
                      ),
                    ),
                  ],
                ),
              ],
            ),
            if (_paperPortfolio != null) ...[
              Container(
                width: double.infinity,
                margin: const EdgeInsets.only(bottom: 10),
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: const Color(0xFF8B5CF6).withOpacity(0.1),
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: const Color(0xFF8B5CF6).withOpacity(0.35)),
                ),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(
                      "Paper Cash: ₹${((_paperPortfolio!['paper_cash_balance'] ?? 200000) as num).toStringAsFixed(0)}",
                      style: const TextStyle(color: Colors.white, fontSize: 11.5, fontWeight: FontWeight.w800),
                    ),
                    Text(
                      "Equity: ₹${((_paperPortfolio!['total_portfolio_value'] ?? 200000) as num).toStringAsFixed(0)}",
                      style: const TextStyle(color: Color(0xFFC4B5FD), fontSize: 11.5, fontWeight: FontWeight.w800),
                    ),
                  ],
                ),
              ),
            ],
            Row(
              children: [
                for (final f in ['ALL', 'LIVE', 'PAPER'])
                  Padding(
                    padding: const EdgeInsets.only(right: 6),
                    child: ChoiceChip(
                      label: Text(f, style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w800)),
                      selected: _filter == f,
                      onSelected: (_) => setState(() => _filter = f),
                      selectedColor: AppTheme.cyan.withOpacity(0.22),
                      backgroundColor: const Color(0xFF080B16),
                      labelStyle: TextStyle(color: _filter == f ? AppTheme.cyan : AppTheme.textSecondary),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 10),
            Expanded(
              child: _loading
                  ? const Center(child: CircularProgressIndicator(color: AppTheme.cyan))
                  : filtered.isEmpty
                      ? const Center(
                          child: Text(
                            "No orders recorded yet.",
                            style: TextStyle(color: AppTheme.textSecondary, fontSize: 12),
                          ),
                        )
                      : ListView.builder(
                          controller: scrollController,
                          itemCount: filtered.length,
                          itemBuilder: (context, idx) {
                            final o = filtered[idx];
                            final sym = (o['symbol'] ?? '--').toString();
                            final action = (o['action'] ?? 'BUY').toString();
                            final oType = (o['order_type'] ?? 'LIMIT').toString();
                            final qty = o['quantity'] ?? 0;
                            final status = (o['status'] ?? 'OPEN').toString();
                            final isPaper = o['is_paper'] == true;
                            final canCancel = ['OPEN', 'TRIGGER_PENDING', 'PENDING', 'MODIFIED'].contains(status.toUpperCase());

                            return Container(
                              margin: const EdgeInsets.only(bottom: 8),
                              padding: const EdgeInsets.all(11),
                              decoration: BoxDecoration(
                                color: const Color(0xFF080B16),
                                borderRadius: BorderRadius.circular(12),
                                border: Border.all(color: AppTheme.cardBorder),
                              ),
                              child: Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          "$action $sym × $qty ($oType)",
                                          style: const TextStyle(color: Colors.white, fontSize: 12.5, fontWeight: FontWeight.w900),
                                        ),
                                        const SizedBox(height: 2),
                                        Text(
                                          "${isPaper ? '🧪 PAPER' : '⚡ LIVE'} • ₹${o['price'] ?? 0}${o['trigger_price'] != null ? ' • Trig ₹${o['trigger_price']}' : ''} • $status",
                                          style: const TextStyle(color: AppTheme.textSecondary, fontSize: 10.5),
                                        ),
                                      ],
                                    ),
                                  ),
                                  if (canCancel && o['id'] != null)
                                    TextButton(
                                      onPressed: () => _cancelOrder(o['id'].toString()),
                                      child: const Text(
                                        "Cancel",
                                        style: TextStyle(color: AppTheme.dangerRose, fontSize: 11, fontWeight: FontWeight.w800),
                                      ),
                                    ),
                                ],
                              ),
                            );
                          },
                        ),
            ),
          ],
        ),
      ),
    );
  }
}
