# Panel Logistik

An internal panel for the staff of a business that runs its own stock: it buys goods from suppliers (Pemasok), stores them on shelves in its Gudang, and sells them through its own marketplace shops. Canonical terms are the ones used in the ERD and the UI.

## Language

### Places

**Gudang**:
A warehouse run by the business.
_Avoid_: Warehouse (except as the ERD column name), depot, hub

**Rak Area**:
One shelf in one **Gudang**, identified by the Gudang plus the shelf name. The same shelf name may exist in two Gudang.
_Avoid_: Bin, slot, location

**Denah Gudang**:
The map of one **Gudang**: its **Rak Area** drawn as rack faces and coloured by stock status, **On Hand** or units sold. The position is read from the shelf name, zone-aisle-rack-level-slot (24D-1-E1-3-2); a name in another format is still shown, apart.
_Avoid_: Floor plan, layout

**Rute Ambil**:
The order in which a picker visits the shelves for the **Pesanan** that are Diproses: aisle by aisle, every second aisle walked backwards, starting and ending at the packing table.
_Avoid_: Pick path, picking list

### Goods and stock

**Inventory List**:
The stock of one SKU: what it is, where it lies and how many there are. A SKU lives in exactly one **Gudang**.
_Avoid_: Inventaris, Produk (the old model's words), item

**On Hand**:
How many units are physically in the **Gudang**.
_Avoid_: Stok fisik

**Order Allocated**:
The part of **On Hand** promised to **Pesanan** that are Diproses or Menunggu Pickup.
_Avoid_: Stok booked, held

**Promo Reserved**:
The part of **On Hand** staff set aside for a promotion. Orders can't use it.

**Available**:
**On Hand** minus **Order Allocated** minus **Promo Reserved**: what can still be promised to new **Pesanan**. Not stored; the app calculates it when it shows it.
_Avoid_: Stok siap jual, free stock

**On The Way**:
Units in **Pembelian** that the **Pemasok** has shipped and that haven't arrived yet.

**Kategori Sekunder / Kategori Tersier**:
The category tree. Primary is a label on a Kategori Sekunder; each SKU has one Kategori Tersier.

### Buying

**Pemasok**:
A supplier the business buys from, often through 1688.
_Avoid_: Seller, vendor

**Pembelian**:
One purchase from a **Pemasok** for one **Gudang**.
_Avoid_: Inbound (except in table names), PO, restock

**Detail Pembelian**:
One SKU line of a **Pembelian**, pointing at an **Inventory List** row: units bought, units that arrived (Jumlah Penerimaan) and units accepted into stock (Jumlah Diterima). The difference between the last two is damaged goods.

**Saran Pembelian**:
How many units of a SKU to buy now, calculated from its sales and its **Posisi Stok**. Advice only; it creates no **Pembelian**.
_Avoid_: Restock suggestion, auto order

**Posisi Stok**:
**Available** plus **On The Way** plus units in **Pembelian** that are still Dipesan, minus units in **Pesanan** that are still Baru.

### Selling

**Toko Marketplace**:
One of the business's own shops on a marketplace such as Shopee or Tokopedia. Its key is the **IDToko**.
_Avoid_: Store, channel, Toko Integrasi

**IDToko**:
The short code (up to 10 characters) that identifies a **Toko Marketplace**. The shop name, Nama Toko, is an ordinary column and can repeat or change. The demo shop is `DEMO`.

**Produk Marketplace**:
A product listing on a marketplace, identified by its Product ID.
_Avoid_: Listing

**Pesanan**:
One order from a **Toko Marketplace**.
_Avoid_: Outbound (except in table names), transaction, sale

**Detail Pesanan**:
One SKU line of a **Pesanan**: which **Inventory List** SKU leaves the Gudang and which **Produk Marketplace** was sold.

**Pembeli**:
The person who placed a **Pesanan**.
_Avoid_: Penerima, customer

### Stock history

**Riwayat Stok Marketplace**:
One entry in the stock history, identified by its number (NoDaftar), with an optional package number and an optional **IDToko**. A sale names its **Toko Marketplace**; a **Pembelian** has none.

**Peristiwa Stok**:
One stock event of a history entry, identified by the entry's number plus its type (Jenis, e.g. Penjualan or Pembelian), with the account that did it. One entry can have several events.

**Riwayat Stok Detail**:
One SKU line of an event: stock before and change. Stock after is calculated (stock before plus change), not stored.

**Kartu Stok**:
The stock history of one SKU in order, with every **Selisih**.

**Selisih**:
Units that changed between two history entries, or since the last one, without an entry of their own.
_Avoid_: Error, loss (the cause isn't known)
