# Spec: Proses Pesanan and Proses Pembelian

Status: ready-for-human (the code is done; the GUESS items need confirming)

Staff move a **Pesanan** and a **Pembelian** through their statuses with buttons, and stock follows. Rewritten 2026-12-20 for the 17-table ERD ([ADR 0002](../../docs/adr/0002-erd-17-tabel-stok-sendiri.md)).

## Pesanan

| Action | Status | Effect |
|---|---|---|
| Proses | Baru → Diproses | Adds to **Order Allocated**. Refused if **Available** is too low or the order has no goods. |
| Kemas | Diproses → Menunggu Pickup | Status only. |
| Kirim | Menunggu Pickup → Sudah Dikirim | Asks for the package number. Takes the goods out of **On Hand** and **Order Allocated**, and writes stock history. |
| Selesaikan | Sudah Dikirim → Selesai | Status only. |
| Batalkan | Baru, Diproses or Menunggu Pickup → Dibatalkan | Releases allocated stock. |

## Pembelian

| Action | Status | Effect |
|---|---|---|
| Tandai Dikirim | Dipesan → Dikirim | Adds to **On The Way**. Optionally records the resi. |
| Terima | Dikirim or Diterima Sebagian → Diterima Sebagian or Selesai | Per product: how many arrived and how many are fit for stock. Adds the fit ones to **On Hand**, takes the arrived ones out of **On The Way**. Writes no stock history (see the ADR). |
| Batalkan | Dipesan or Dikirim → Dibatalkan | Takes the goods out of **On The Way**. |

Tandai Dikirim and Terima are refused when a SKU isn't in the **Inventory List** or is stored in a different **Gudang** than Gudang Tujuan.

## Both

- Each action happens completely or not at all, and can't run twice on the same document.
- In the panel, the status, Order Allocated, On The Way and received quantities only change through these actions. Details can be edited only in the first status, and deleted only in the first status or Dibatalkan. The superuser can still bypass this in Django admin.
- `python manage.py hitung_ulang_allocated` checks Order Allocated against the orders; `--simpan` corrects it.

## To confirm

- [ ] The status names of both flows.
- [ ] Jumlah Penerimaan Pembelian = units that arrived; Jumlah Diterima = units accepted into stock. The team's data has Rupiah in the first one.
- [ ] A purchase can't be cancelled once something has arrived. If the rest never comes, it stays Diterima Sebagian.

## Out of scope

Returns, courier data, bundles, label printing, marketplace API sync.
