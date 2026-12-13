# Panel Logistik

An internal panel for a fulfillment (3PL) operator's staff: Sellers store their goods in the operator's Gudang, and the operator packs and ships the Pesanan that come in from the Sellers' marketplace shops. Canonical terms are the Indonesian ones used in the ERD and the UI.

## Language

### Parties and places

**Seller**:
A business that pays the operator to store and ship its goods. The operator's customer.
_Avoid_: Client, merchant, customer, account

**Toko Integrasi**:
One marketplace shop (e.g. on Shopee or Tokopedia) belonging to a **Seller**, from which **Pesanan** arrive.
_Avoid_: Store, shop, channel

**Gudang**:
A warehouse run by the operator, where **Seller** goods are held as **Inventaris**.
_Avoid_: Warehouse, depot, hub

**Penerima**:
The marketplace buyer a **Pesanan** is delivered to. Not a party the operator has a relationship with.
_Avoid_: Customer, buyer, end user

### Goods and stock

**Produk**:
One item a **Seller** sells, identified by its SKU within that **Seller**. A bundling Produk is sold as a set of other Produk (its **Komponen Bundle**) and has no **Inventaris** or **Detail Inbound** of its own.
_Avoid_: Item, SKU, article

**Komponen Bundle**:
One non-bundling **Produk** inside a bundling **Produk**, with how many units go into one bundle. Selling a bundle books stock on its components.
_Avoid_: Bundle item, kit part, BOM line

**Inventaris**:
The stock of one **Produk** in one **Gudang**.
_Avoid_: Stock record, inventory item

**Stok Fisik**:
How many units of a **Produk** are physically in a **Gudang**.
_Avoid_: On hand, quantity

**Stok Booked**:
The part of **Stok Fisik** already promised to open **Pesanan**.
_Avoid_: Reserved, allocated, held

**Stok Siap Jual**:
**Stok Fisik** minus **Stok Booked**: what can still be promised to new **Pesanan**.
_Avoid_: Available stock, free stock

**Inbound**:
One shipment of goods from a **Seller** into a **Gudang**, which is received and quality-checked before it becomes **Stok Fisik**.
_Avoid_: Receiving, delivery, restock, ASN

**Detail Inbound**:
One **Produk** line of an **Inbound**: how many units were sent, passed QC, or arrived damaged.
_Avoid_: Inbound item, inbound line

### Orders and shipping

**Pesanan**:
A marketplace order received through a **Toko Integrasi**, fulfilled from a single **Gudang**.
_Avoid_: Order, transaction, sale

**Detail Pesanan**:
One **Produk** line of a **Pesanan**, with quantity and the unit price the **Penerima** paid.
_Avoid_: Order item, order line

**Pengiriman**:
The courier handover of one **Pesanan**: courier, service, tracking number (resi) and shipping cost. A **Pesanan** has at most one.
_Avoid_: Shipment, delivery, dispatch

### Money

**Mutasi Tagihan**:
One entry in a **Seller**'s billing ledger: a deposit top-up (money in) or a fee charged by the operator (money out). It belongs to exactly one of a **Seller** (top-ups, storage fees) or a **Pesanan** (order fees, which reach the Seller through the Pesanan's **Toko Integrasi**).
_Avoid_: Transaction, invoice, charge, payment

**Saldo Deposit**:
A **Seller**'s current balance: the sum of its own **Mutasi Tagihan** plus those of its **Pesanan**.
_Avoid_: Balance, wallet, credit
