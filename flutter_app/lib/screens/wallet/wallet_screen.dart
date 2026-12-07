import 'dart:io';

import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';
import 'package:provider/provider.dart';

import '../../models/models.dart';
import '../../providers/auth_provider.dart';
import '../../providers/wallet_provider.dart';
import '../../services/api_service.dart';
import '../../theme/app_theme.dart';
import '../../widgets/widgets.dart';
import '../home/host_detail_screen.dart' show requireRegistered;

class WalletScreen extends StatefulWidget {
  const WalletScreen({super.key});

  @override
  State<WalletScreen> createState() => _WalletScreenState();
}

class _WalletScreenState extends State<WalletScreen> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<WalletProvider>().loadAll();
    });
  }

  /// Guest hai to upgrade sheet dikhao (existing shared flow) — false = block.
  Future<bool> _requireReg() => requireRegistered(context);

  Future<void> _openRecharge(CoinPackage pack) async {
    if (!await _requireReg()) return;
    if (!mounted) return;
    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _RechargeSheet(pack: pack),
    );
    if (mounted) context.read<WalletProvider>().loadAll();
  }

  Future<void> _customRecharge() async {
    final ctrl = TextEditingController();
    final amt = await showDialog<num>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Custom amount'),
        content: TextField(
          controller: ctrl,
          keyboardType: TextInputType.number,
          decoration: const InputDecoration(labelText: 'Amount (₹) — ₹1 = 1 coin, no bonus'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.of(ctx).pop(), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () => Navigator.of(ctx).pop(num.tryParse(ctrl.text.trim())),
            child: const Text('Next'),
          ),
        ],
      ),
    );
    if (amt == null || amt <= 0 || !mounted) return;
    if (!await _requireReg()) return;
    if (!mounted) return;
    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _RechargeSheet(
        pack: CoinPackage(id: 'custom', payAmount: amt, getAmount: amt.toInt()),
      ),
    );
    if (mounted) context.read<WalletProvider>().loadAll();
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    return Scaffold(
      appBar: AppBar(
        title: const Text('💰 Talktime Wallet', style: TextStyle(fontWeight: FontWeight.w900)),
        actions: [
          Padding(padding: const EdgeInsets.only(right: 12), child: Center(child: CoinChip(auth.balance))),
        ],
      ),
      body: Consumer<WalletProvider>(
        builder: (context, wp, _) {
          if (wp.loading && wp.packages.isEmpty) {
            return const Center(child: CircularProgressIndicator(color: AppTheme.primary));
          }
          return RefreshIndicator(
            color: AppTheme.primary,
            onRefresh: wp.loadAll,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              children: [
                // Balance card
                Container(
                  margin: const EdgeInsets.all(16),
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    gradient: const LinearGradient(colors: [AppTheme.primary, AppTheme.primaryDark]),
                    borderRadius: BorderRadius.circular(18),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text('TOTAL BALANCE', style: TextStyle(fontSize: 11, color: Colors.white70, letterSpacing: 1)),
                      const SizedBox(height: 6),
                      Text('🪙 ${auth.balance % 1 == 0 ? auth.balance.toInt() : auth.balance.toStringAsFixed(1)}',
                          style: const TextStyle(fontSize: 34, fontWeight: FontWeight.w900)),
                      const SizedBox(height: 4),
                      Text('~₹${auth.balance.toStringAsFixed(0)} Talktime', style: const TextStyle(fontSize: 12, color: Colors.white70)),
                    ],
                  ),
                ),

                // Load error — blank ki jagah dikho + retry (packs silently gayab na hon)
                if (wp.error != null)
                  Container(
                    margin: const EdgeInsets.fromLTRB(16, 0, 16, 12),
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: AppTheme.danger.withOpacity(0.12),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: AppTheme.danger.withOpacity(0.4)),
                    ),
                    child: Row(
                      children: [
                        const Icon(Icons.error_outline, color: AppTheme.danger, size: 22),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('Data load nahi ho paya',
                                  style: TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: AppTheme.danger)),
                              Text(wp.error!, maxLines: 2, overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                            ],
                          ),
                        ),
                        TextButton(onPressed: wp.loading ? null : wp.loadAll, child: const Text('Retry')),
                      ],
                    ),
                  ),

                const SectionTitle('⚡ Recharge Packs'),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: Text('Pay ₹ → Get coins (1 coin = ₹1). Bonus coins free.',
                      style: const TextStyle(fontSize: 12, color: AppTheme.textMuted)),
                ),
                const SizedBox(height: 10),
                if (wp.packages.isEmpty)
                  Container(
                    margin: const EdgeInsets.symmetric(horizontal: 16),
                    padding: const EdgeInsets.symmetric(vertical: 22),
                    decoration: BoxDecoration(
                      color: AppTheme.card,
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(color: AppTheme.border),
                    ),
                    child: Column(
                      children: [
                        const Text('Coin packs load nahi hue 😕',
                            style: TextStyle(fontSize: 13, color: AppTheme.textMuted)),
                        const SizedBox(height: 10),
                        OutlinedButton.icon(
                          onPressed: wp.loading ? null : () => wp.loadAll(),
                          icon: const Icon(Icons.refresh, size: 16),
                          label: const Text('Retry'),
                        ),
                      ],
                    ),
                  )
                else
                  GridView.builder(
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                      crossAxisCount: 3,
                      mainAxisSpacing: 10,
                      crossAxisSpacing: 10,
                      childAspectRatio: 0.82,
                    ),
                    itemCount: wp.packages.length,
                    itemBuilder: (context, i) {
                      final p = wp.packages[i];
                      return InkWell(
                        borderRadius: BorderRadius.circular(16),
                        onTap: () => _openRecharge(p),
                        child: Stack(
                          children: [
                            Container(
                              padding: const EdgeInsets.all(12),
                              decoration: BoxDecoration(
                                color: AppTheme.card,
                                borderRadius: BorderRadius.circular(16),
                                border: Border.all(color: p.isBest ? AppTheme.primary : AppTheme.border, width: p.isBest ? 2 : 1),
                              ),
                              child: Column(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  if (p.isBest)
                                    const Align(
                                      alignment: Alignment.topRight,
                                      child: Text('BEST', style: TextStyle(fontSize: 9, fontWeight: FontWeight.w900, color: AppTheme.warning)),
                                    ),
                                  Text('🪙 ${p.getAmount}', style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 20)),
                                  const SizedBox(height: 4),
                                  Text('Pay ₹${p.payAmount}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15, color: AppTheme.primary)),
                                  if (p.bonus > 0)
                                    Text('+${p.bonus} bonus', style: const TextStyle(fontSize: 10, color: AppTheme.success, fontWeight: FontWeight.w700)),
                                  Text(p.label.isNotEmpty ? p.label : p.id.replaceAll('pack_', ''),
                                      style: const TextStyle(fontSize: 9, color: AppTheme.textMuted)),
                                ],
                              ),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
                TextButton.icon(
                  onPressed: _customRecharge,
                  icon: const Icon(Icons.add, size: 16),
                  label: const Text('Custom amount (₹1 = 1 coin)', style: TextStyle(fontSize: 13)),
                  style: TextButton.styleFrom(padding: const EdgeInsets.symmetric(horizontal: 16)),
                ),
                const SizedBox(height: 6),

                // My recharge requests
                if (wp.recharges.isNotEmpty) ...[
                  const SectionTitle('🕐 My Recharge Requests'),
                  ...wp.recharges.map((r) => _rechargeTile(r)),
                ],

                const SectionTitle('🧾 Transactions (last 90 days)'),
                if (wp.transactions.isEmpty)
                  const EmptyView(emoji: '🧾', title: 'No transactions yet', subtitle: 'Recharge karke start karo.\n90 din purane transactions dikhai nahi de sakte.')
                else
                  ...wp.transactions.map((t) => ListTile(
                        dense: true,
                        leading: CircleAvatar(
                          backgroundColor: t.isCredit ? AppTheme.success.withOpacity(0.15) : AppTheme.danger.withOpacity(0.15),
                          child: Text(t.isCredit ? '➕' : '➖', style: const TextStyle(fontSize: 16)),
                        ),
                        title: Text(t.description.isEmpty ? (t.isCredit ? 'Credit' : 'Debit') : t.description,
                            style: const TextStyle(fontSize: 13), maxLines: 1, overflow: TextOverflow.ellipsis),
                        subtitle: Text(_fmtDate(t.date), style: const TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                        trailing: Text(
                          '${t.isCredit ? '+' : '−'}🪙${t.amount % 1 == 0 ? t.amount.toInt() : t.amount}',
                          style: TextStyle(fontWeight: FontWeight.w800,
                              color: t.isCredit ? AppTheme.success : AppTheme.danger),
                        ),
                      )),
                const SizedBox(height: 24),
              ],
            ),
          );
        },
      ),
    );
  }

  String _fmtDate(DateTime? d) => d == null ? '-' : '${d.day}/${d.month}/${d.year}';

  Widget _rechargeTile(RechargeItem r) {
    final color = r.status == 'approved' ? AppTheme.success : r.status == 'rejected' ? AppTheme.danger : AppTheme.warning;
    final label = r.status == 'approved' ? 'Approved ✅' : r.status == 'rejected' ? 'Rejected ❌' : 'Pending ⏳';
    return Container(
      margin: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppTheme.card,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: color.withOpacity(0.4)),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Pay ₹${r.amountInr} → 🪙 ${r.coins}', style: const TextStyle(fontWeight: FontWeight.w800)),
                Text(
                  r.status == 'rejected' && r.rejectReason != null
                      ? r.rejectReason!
                      : (r.ref != null ? 'Ref: ${r.ref} · ${_fmtDate(r.date)}' : _fmtDate(r.date)),
                  style: const TextStyle(fontSize: 11, color: AppTheme.textMuted),
                ),
              ],
            ),
          ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
            decoration: BoxDecoration(color: color.withOpacity(0.15), borderRadius: BorderRadius.circular(20)),
            child: Text(label, style: TextStyle(fontSize: 11, color: color, fontWeight: FontWeight.w700)),
          ),
        ],
      ),
    );
  }
}

/// Recharge sheet — QR deposit (screenshot + UTR, admin approve ke baad coins).
class _RechargeSheet extends StatefulWidget {
  final CoinPackage pack;
  const _RechargeSheet({required this.pack});

  @override
  State<_RechargeSheet> createState() => _RechargeSheetState();
}

class _RechargeSheetState extends State<_RechargeSheet> {
  File? _screenshot;
  final _utrCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    // Admin-uploaded payment QR load (provider me cache rehta hai)
    Future.microtask(() {
      if (mounted) context.read<WalletProvider>().loadPaymentQr();
    });
  }

  @override
  void dispose() {
    _utrCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickScreenshot() async {
    final picker = ImagePicker();
    final picked = await picker.pickImage(source: ImageSource.gallery, imageQuality: 70);
    if (picked != null && mounted) {
      setState(() => _screenshot = File(picked.path));
    }
  }

  Future<void> _submitDeposit() async {
    final wp = context.read<WalletProvider>();
    if (wp.submitting) return; // double-tap guard
    if (_screenshot == null) {
      showSnack(context, 'Payment ka screenshot upload karo', error: true);
      return;
    }
    // UTR normalize: trim, spaces/dashes hatao, uppercase — 12-22 alnum
    final utr = _utrCtrl.text.trim().replaceAll(RegExp(r'[\s\-]'), '').toUpperCase();
    if (!RegExp(r'^[A-Z0-9]{12,22}$').hasMatch(utr)) {
      showSnack(context, 'UTR / Transaction ID sahi nahi — 12-22 characters ka UPI reference daalo',
          error: true);
      return;
    }
    try {
      final ext = _screenshot!.path.split('.').last.toLowerCase();
      final safeExt = const ['jpg', 'jpeg', 'png', 'webp'].contains(ext) ? ext : 'jpg';
      final bytes = await _screenshot!.readAsBytes();
      await wp.submitDeposit(
        amount: widget.pack.payAmount,
        packId: widget.pack.id == 'custom' ? null : widget.pack.id,
        utr: utr,
        screenshotBytes: bytes,
        screenshotName: 'deposit_${DateTime.now().millisecondsSinceEpoch}.$safeExt',
      );
      if (!mounted) return;
      await showDialog(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('✅ Deposit request bhej di gayi'),
          content: const Text('Request admin ko bhej di gayi, approval ke baad coins add honge.'),
          actions: [
            ElevatedButton(onPressed: () => Navigator.of(ctx).pop(), child: const Text('OK')),
          ],
        ),
      );
      if (mounted) Navigator.of(context).pop(); // wapas wallet
    } on ApiException catch (e) {
      // UTR mismatch / duplicate / unreadable screenshot — form data preserve rehta hai
      if (mounted) showSnack(context, e.message, error: true);
    } catch (e) {
      if (mounted) showSnack(context, 'Deposit failed: $e', error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final wp = context.watch<WalletProvider>();
    final p = widget.pack;
    final title = p.id == 'custom'
        ? 'Custom amount'
        : (p.label.isNotEmpty ? p.label : p.id.replaceAll('pack_', ''));
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        decoration: const BoxDecoration(
            color: AppTheme.card, borderRadius: BorderRadius.vertical(top: Radius.circular(24))),
        padding: const EdgeInsets.all(20),
        child: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Text('⚡ $title', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900)),
            const SizedBox(height: 4),
            Text(
              'Pay ₹${p.payAmount} → Get 🪙${p.totalCoins} coins'
              '${p.bonus > 0 ? ' (${p.getAmount} + ${p.bonus} bonus)' : ''}',
              style: const TextStyle(color: AppTheme.warning, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 16),
            const Text('STEP 1 — QR scan karke UPI se pay karo',
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppTheme.accent)),
            const SizedBox(height: 8),
            if (wp.paymentQr == null && wp.qrError == null)
              const Center(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: CircularProgressIndicator(color: AppTheme.primary),
                ),
              )
            else if (wp.qrError != null)
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: AppTheme.cardAlt,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppTheme.warning.withOpacity(0.5)),
                ),
                child: Column(children: [
                  Text(wp.qrError!,
                      textAlign: TextAlign.center,
                      style: const TextStyle(color: AppTheme.textMuted, fontSize: 13)),
                  TextButton.icon(
                    onPressed: wp.submitting ? null : () => wp.loadPaymentQr(),
                    icon: const Icon(Icons.refresh, size: 16),
                    label: const Text('Retry'),
                  ),
                ]),
              )
            else ...[
              GestureDetector(
                onTap: () => showDialog(
                  context: context,
                  builder: (_) => Dialog(
                    backgroundColor: Colors.white,
                    child: CachedNetworkImage(imageUrl: wp.paymentQr!.qrUrl, fit: BoxFit.contain),
                  ),
                ),
                child: Container(
                  width: double.infinity,
                  height: 210,
                  decoration: BoxDecoration(
                    color: AppTheme.cardAlt,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: AppTheme.border),
                  ),
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(12),
                    child: CachedNetworkImage(
                      imageUrl: wp.paymentQr!.qrUrl,
                      fit: BoxFit.contain,
                      width: double.infinity,
                      height: double.infinity,
                      errorWidget: (_, __, ___) => const Center(
                        child: Text('QR image load nahi hui', style: TextStyle(color: AppTheme.textMuted)),
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 10),
              if (wp.paymentQr!.payeeName != null && wp.paymentQr!.payeeName!.isNotEmpty)
                Text('Pay to: ${wp.paymentQr!.payeeName}',
                    textAlign: TextAlign.center,
                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
              if (wp.paymentQr!.upiId != null && wp.paymentQr!.upiId!.isNotEmpty)
                Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Flexible(
                      child: SelectableText('UPI: ${wp.paymentQr!.upiId}',
                          style: const TextStyle(
                              fontSize: 14, fontWeight: FontWeight.w700, color: AppTheme.warning)),
                    ),
                    IconButton(
                      icon: const Icon(Icons.copy, size: 18, color: AppTheme.textMuted),
                      onPressed: () {
                        Clipboard.setData(ClipboardData(text: wp.paymentQr!.upiId!));
                        showSnack(context, 'UPI ID copied!');
                      },
                    ),
                  ],
                ),
            ],
            const SizedBox(height: 16),
            const Text('STEP 2 — Payment ka screenshot upload karo',
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppTheme.accent)),
            const SizedBox(height: 8),
            GestureDetector(
              onTap: _pickScreenshot,
              child: Container(
                width: double.infinity,
                height: 140,
                decoration: BoxDecoration(
                  color: AppTheme.cardAlt,
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: _screenshot != null ? AppTheme.primary : AppTheme.border),
                ),
                child: _screenshot != null
                    ? Stack(children: [
                        ClipRRect(
                          borderRadius: BorderRadius.circular(12),
                          child: Image.file(_screenshot!,
                              fit: BoxFit.cover, width: double.infinity, height: double.infinity),
                        ),
                        Positioned(
                          right: 8,
                          top: 8,
                          child: GestureDetector(
                            onTap: () => setState(() => _screenshot = null),
                            child: Container(
                              padding: const EdgeInsets.all(4),
                              decoration: const BoxDecoration(color: AppTheme.danger, shape: BoxShape.circle),
                              child: const Icon(Icons.close, color: Colors.white, size: 18),
                            ),
                          ),
                        ),
                      ])
                    : Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: const [
                          Icon(Icons.camera_alt, color: AppTheme.textMuted, size: 32),
                          SizedBox(height: 8),
                          Text('Screenshot upload karo (payment proof)',
                              style: TextStyle(fontSize: 13, color: AppTheme.textMuted)),
                        ],
                      ),
              ),
            ),
            const SizedBox(height: 14),
            const Text('STEP 3 — UTR / Transaction ID daalo',
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppTheme.accent)),
            const SizedBox(height: 8),
            TextField(
              controller: _utrCtrl,
              textCapitalization: TextCapitalization.characters,
              decoration: const InputDecoration(
                labelText: 'UPI Transaction Ref / UTR',
                helperText: '12-22 digits/letters — payment app me "UTR" / "UPI Ref No" milega',
                helperMaxLines: 2,
              ),
            ),
            const SizedBox(height: 18),
            SizedBox(
              height: 50,
              child: ElevatedButton(
                onPressed: wp.submitting || _screenshot == null ? null : _submitDeposit,
                child: wp.submitting
                    ? const SizedBox(
                        height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                    : const Text('Submit Deposit Request', style: TextStyle(fontWeight: FontWeight.w700)),
              ),
            ),
          ]),
        ),
      ),
    );
  }
}
