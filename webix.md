# WEBIX UI BEST PRACTICES & ANTI-BUG GUIDELINES (WEBIX.MD)
**Standar Resmi Pengembangan Frontend Webix UI untuk Sistem POS Enterprise**

Dokumen ini disusun berdasarkan evaluasi masalah nyata dalam pengembangan antarmuka Webix UI. Seluruh pengembang dan AI Assistant **WAJIB** mematuhi pedoman ini agar bug fatal (seperti UI macet, tombol tidak merespon, layout pecah, atau error `is not a function`) tidak pernah terjadi lagi.

---

## 1. PENGAMBILAN & ITERASI DATA KOMPONEN (DATASTORE ITERATION)

### ❌ KESALAHAN FATAL:
Memanggil method `.each()` langsung pada objek view component:
```javascript
// SALAH BESAR - Menyebabkan "TypeError: cartTable.each is not a function"
const cartTable = $$("cart_grid");
cartTable.each(function(row) { ... }); 
```

### ✅ CARA YANG BENAR (BEST PRACTICE):

#### Pilihan A: Menggunakan `.serialize()` (SANGAT DIREKOMENDASIKAN)
Metode ini mengonversi seluruh data tabel/list menjadi array JavaScript murni:
```javascript
const cartTable = $$("cart_grid");
const items = cartTable.serialize(); // Mengembalikan Array murni: [ { id: "...", qty: 1 }, ... ]

for (let i = 0; i < items.length; i++) {
  const row = items[i];
  console.log(row.id, row.qty);
}
```

#### Pilihan B: Menggunakan `.data.each()`
Jika ingin menggunakan iterasi internal DataStore Webix:
```javascript
$$("cart_grid").data.each(function(row) {
  console.log(row.id, row.qty);
});
```

#### Pilihan C: Menggunakan `.eachRow()`
```javascript
$$("cart_grid").eachRow(function(rowId) {
  const row = $$("cart_grid").getItem(rowId);
  console.log(row);
});
```

---

## 2. EVENT HANDLING (KLIK PADA ELEMEN DATA)

### ❌ KESALAHAN FATAL:
Menempelkan inline HTML `onclick="..."` di dalam string template Webix:
```javascript
// SALAH - Sering gagal akibat event bubbling Webix atau string quote escaping
template: `<div class="card" onclick="addProduct('${obj.id}')">...</div>`
```

### ✅ CARA YANG BENAR (BEST PRACTICE):

#### A. Pada Dataview & List: Gunakan Event `onItemClick`
```javascript
{
  view: "dataview",
  id: "catalog_dataview",
  select: false,
  type: {
    template: `<div class="card">...</div>` // Murni HTML tanpa onclick
  },
  on: {
    onItemClick: function(id) {
      const item = this.getItem(id); // Langsung mendapatkan objek data yang diklik
      if (item) {
        addProductToCart(item);
      }
    }
  }
}
```

#### B. Pada Datatable: Gunakan Properti `onClick` Webix
Untuk tombol inline di dalam kolom tabel (`+`, `-`, tombol hapus `✕`):
```javascript
// 1. Di kolom Datatable, gunakan nama class CSS penanda:
columns: [
  {
    id: "qty",
    header: "QTY",
    template: `
      <button class="btn-qty btn-qty-minus">-</button>
      <span>#qty#</span>
      <button class="btn-qty btn-qty-plus">+</button>
    `
  },
  {
    id: "del",
    header: "",
    template: `<span class="btn-del-item">✕</span>`
  }
],
// 2. Pasang handler di properti onClick datatable:
onClick: {
  "btn-qty-minus": function(event, cell) {
    updateCartQty(cell.row, -1);
    return false; // Mencegah row selection
  },
  "btn-qty-plus": function(event, cell) {
    updateCartQty(cell.row, 1);
    return false;
  },
  "btn-del-item": function(event, cell) {
    deleteCartItem(cell.row);
    return false;
  }
}
```

---

## 3. ATURAN TATA LETAK & DIMENSI (LAYOUT SIZING)

### ❌ KESALAHAN FATAL:
Menulis persentase string pada kolom layout:
```javascript
// SALAH - Menyebabkan Webix Crash: "size is not number $layout2"
cols: [
  { width: "55%", rows: [...] },
  { width: "45%", rows: [...] }
]
```

### ✅ CARA YANG BENAR (BEST PRACTICE):
Gunakan rasio `gravity` untuk membagi proporsi layar atau angka integer (piksel):
```javascript
cols: [
  { gravity: 55, rows: [...] }, // 55% proporsi layar
  { view: "resizer", width: 1 },
  { gravity: 45, rows: [...] }  // 45% proporsi layar
]
```
* **Ukuran Tetap:** Gunakan angka murni integer (`height: 52`, `width: 400`). **JANGAN** tulis `"52px"` atau `"400px"`.

---

## 4. CONTAINER VIEWPORT & MENCEGAH ELEMEN HILANG

### Masalah:
Komponen Datatable tanpa pembatas tinggi dapat memanjang ke bawah dan mendorong kotak Grand Total serta tombol Checkout keluar dari layar (`100vh` dengan `overflow: hidden`).

### ✅ CARA YANG BENAR (BEST PRACTICE):
1. Berikan `scroll: "y"` pada Datatable agar tabel memiliki scrollbar vertikal mandiri.
2. Bungkus elemen ringkasan bawah (Voucher, Grand Total, Tombol Bayar) di dalam kontainer dengan tinggi tetap (`height: 220`).
```javascript
rows: [
  // Datatable fleksibel dengan scroll internal
  {
    view: "datatable",
    id: "cart_grid",
    scroll: "y"
  },
  // Container bawah tetap kokoh terlihat di layar
  {
    height: 220,
    rows: [
      { id: "box_voucher", height: 38, ... },
      { id: "box_grand_total", height: 64, ... },
      { view: "button", id: "btn_bayar", height: 52, ... }
    ]
  }
]
```

---

## 5. PEMBARUAN NILAI REAKTIF PADA WEBIX

### ❌ KESALAHAN FATAL:
Hanya mengandalkan `document.getElementById(...)` pada template Webix. Jika komponen di-render ulang oleh Webix, elemen DOM bisa terlepas dari referensi JavaScript.

### ✅ CARA YANG BENAR (BEST PRACTICE):
Gunakan template function dengan ID komponen Webix, lalu panggil `.refresh()`:
```javascript
// 1. Definisikan komponen Webix dengan ID dan fungsi template:
{
  id: "box_grand_total",
  height: 64,
  borderless: true,
  template: function() {
    const total = currentCalculation ? currentCalculation.grand_total : 0;
    return `
      <div class="grand-total-container">
        <span class="grand-total-tag">GRAND TOTAL</span>
        <span id="disp-grand-total-val" class="grand-total-number">${formatRupiah(total)}</span>
      </div>
    `;
  }
}

// 2. Saat data berubah di JavaScript, panggil refresh:
currentCalculation = responseData;
if ($$("box_grand_total")) {
  $$("box_grand_total").refresh();
}
```

---

## 6. INTEGRASI API, JWT, & TOKEN EXCEPTION HANDLING

1. **Format Header:** Semua fetch wajib mengirimkan:
   ```javascript
   headers: {
     "Authorization": "Bearer " + token,
     "Content-Type": "application/json"
   }
   ```
2. **Handling Token Tidak Sah / Kadaluarsa:**
   Backend Flask-JWT-Extended mengembalikan:
   * `401 Unauthorized`: Token hilang atau telah kadaluarsa (*expired*).
   * `422 Unprocessable Entity`: Token korup, string dummy, atau salah format.
   
   Frontend **WAJIB** mengecek keduanya:
   ```javascript
   if (response.status === 401 || response.status === 422) {
     localStorage.clear();
     webix.alert({
       title: "Sesi Tidak Valid",
       text: "Sesi otentikasi tidak valid atau telah berakhir. Silakan login kembali.",
       type: "alert-warning"
     }).then(() => {
       window.location.href = "login.html";
     });
     return null;
   }
   ```

---

## 7. PENCETAKAN STRUK & DOKUMEN THERMAL (PRINT ISOLATION)

### ❌ KESALAHAN FATAL:
Memanggil `window.print()` langsung dari window utama browser:
```javascript
// SALAH BESAR - Menyebabkan seluruh layar kasir (header, background chart, tabel, backdrop modal) ikut tercetak seperti screenshot terpotong!
click: function() {
  window.print();
  $$("win_struk_modal").close();
}
```

### ✅ CARA YANG BENAR (BEST PRACTICE):

Gunakan teknik **Hidden Iframe Printing Isolation**:
1. Buat elemen `<iframe>` tersembunyi secara dinamis.
2. Tuliskan hanya markup struk teks bersih (`<pre>`) dengan ukuran kertas thermal (e.g. `@page { size: 80mm auto; margin: 4mm 2mm; }`).
3. Panggil `printFrame.contentWindow.print()` setelah iframe selesai dimuat.

```javascript
function printReceiptDocument(receiptText) {
  if (!receiptText) return;

  let printFrame = document.getElementById("pos_receipt_print_frame");
  if (printFrame) {
    printFrame.remove();
  }

  printFrame = document.createElement("iframe");
  printFrame.id = "pos_receipt_print_frame";
  printFrame.setAttribute("style", "position:fixed;top:-9999px;left:-9999px;width:1px;height:1px;border:0;opacity:0;");
  document.body.appendChild(printFrame);

  const frameDoc = printFrame.contentWindow.document;
  frameDoc.open();
  frameDoc.write(`<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <title>Struk Pembayaran POS</title>
  <style>
    @page {
      size: 80mm auto;
      margin: 4mm 2mm;
    }
    @media print {
      html, body {
        margin: 0;
        padding: 0;
        background: #FFFFFF;
        color: #000000;
        width: 100%;
      }
    }
    body {
      font-family: 'Courier New', Courier, monospace;
      font-size: 12px;
      line-height: 1.35;
      color: #000000;
      background-color: #FFFFFF;
      margin: 0;
      padding: 4px;
    }
    pre {
      margin: 0;
      font-family: inherit;
      white-space: pre-wrap;
      word-break: break-all;
    }
  </style>
</head>
<body>
  <pre>${escapeHtml(receiptText)}</pre>
</body>
</html>`);
  frameDoc.close();

  setTimeout(() => {
    try {
      printFrame.contentWindow.focus();
      printFrame.contentWindow.print();
    } catch (e) {
      console.error("Gagal mencetak struk:", e);
    }
  }, 250);
}
```

Sebagai pengaman tambahan, selalu sertakan stylesheet `@media print` pada halaman utama untuk menyembunyikan header, backdrop modal Webix (`.webix_modal_cover`), dan container tabbed dashboard jika terjadi pencetakan langsung lewat tombol shortcut keyboard (`Ctrl + P`).

---

## 8. PENGHAPUSAN MODAL WINDOW AGAR TIDAK DUPLIKAT ID ("Non unique view id")

### Penyebab Masalah:
Saat window modal ditutup dengan tombol `x` atau `.close()`, Webix secara default hanya menyembunyikan (*hide*) window tersebut. Elemen window dan semua komponen anak di dalamnya (misal `txt_cash_tendered`, `disp_change_box`) masih tersimpan di memori Webix. Jika window tersebut dibuat ulang via `webix.ui({ view: "window", ... })`, Webix akan memunculkan rentetan peringatan toast kuning: **"Non unique view id: ..."**.

### Cara yang Benar:
1. Sebelum membuat window, hancurkan (*destroy*) instance lama jika ada.
2. Pasang event listener `onHide` agar otomatis membersihkan diri saat modal ditutup.
```javascript
// 1. Bersihkan instance lama jika masih ada di memori
if ($$("win_checkout_modal")) {
  $$("win_checkout_modal").destructor();
}

// 2. Buat window dengan auto-destructor saat di-hide/close
webix.ui({
  view: "window",
  id: "win_checkout_modal",
  modal: true,
  close: true,
  on: {
    onHide: function() {
      this.destructor(); // Menghancurkan window beserta seluruh ID komponen anaknya
    }
  },
  body: { ... }
}).show();
```

---

## 9. PENGISIAN KONTEN DINAMIS PADA WEBIX TEMPLATE (DILARANG `.setHTML()`)

### ❌ KESALAHAN FATAL:
Memanggil method `.setHTML(...)` pada objek `view: "template"`:
```javascript
// SALAH BESAR - Menyebabkan "TypeError: $$("...").setHTML is not a function"
// Menghentikan seluruh eksekusi JavaScript berikutnya sehingga tabel/dashboard menjadi KOSONG TOTAL!
$$("card_rev_box").setHTML(`<div>${revText}</div>`);
```

### ✅ CARA YANG BENAR (BEST PRACTICE):

#### Pilihan A: Menggunakan `.setValues(data)` dengan Template Function (SANGAT DIREKOMENDASIKAN)
Definisikan template view dengan properti `template: function(obj) { ... }` dan perbarui data dengan `.setValues(data)`:
```javascript
// 1. Inisialisasi komponen template
{
  id: "card_rev_box",
  view: "template",
  borderless: true,
  data: { title: "TOTAL PENDAPATAN", value: "Rp 0", sub: "Semua transaksi sah" },
  template: function(obj) {
    return `
      <div class="metric-card">
        <div class="metric-card-title">${obj.title}</div>
        <div class="metric-card-value">${obj.value}</div>
        <div class="metric-card-sub">${obj.sub}</div>
      </div>
    `;
  }
}

// 2. Saat data API diterima, update nilainya secara reaktif
$$("card_rev_box").setValues({
  title: "TOTAL PENDAPATAN",
  value: revText,
  sub: "Semua transaksi sah"
});
```

#### Pilihan B: Menggunakan `.define("template", html)` dan `.refresh()`
```javascript
$$("card_rev_box").define("template", `
  <div class="metric-card">
    <div class="metric-card-title">TOTAL PENDAPATAN</div>
    <div class="metric-card-value">${revText}</div>
  </div>
`);
$$("card_rev_box").refresh();
```

---

## 10. PENGGUNAAN PROGRESS BAR / LOADING INDICATOR (DILARANG `.showProgress()` TANPA EXTEND)

### ❌ KESALAHAN FATAL:
Memanggil `.showProgress()` langsung pada komponen view tanpa meng-extend `webix.ProgressBar`:
```javascript
// SALAH BESAR - Menyebabkan "TypeError: datatable.showProgress is not a function"
$$("datatable_trx").showProgress({ type: "icon" });
```

### ✅ CARA YANG BENAR (BEST PRACTICE):
Jika ingin menggunakan progress indicator, komponen WAJIB di-extend terlebih dahulu:
```javascript
webix.extend($$("datatable_trx"), webix.ProgressBar);
$$("datatable_trx").showProgress({ type: "icon" });
// Setelah data selesai dimuat:
$$("datatable_trx").hideProgress();
```
Atau cukup biarkan pemuatan data asinkron berjalan langsung tanpa memanggil `showProgress` manual untuk menghindari potensi crash library.

---

## 11. CHECKLIST SEBELUM MERILIS HALAMAN WEBIX

- [ ] Tidak ada pemanggilan `setHTML(...)` pada template. Selalu gunakan `.setValues(data)` atau `.define("template", ...); .refresh()`.
- [ ] Tidak ada pemanggilan `.showProgress()` tanpa `webix.extend(view, webix.ProgressBar)`.
- [ ] Tidak ada lagi pemanggilan `datatable.each(...)`. Selalu gunakan `cartTable.serialize()` atau `cartTable.data.each(...)`.
- [ ] Tidak ada `onclick` inline di template dataview/datatable. Gunakan `onItemClick` atau properti `onClick`.
- [ ] Tidak ada pemanggilan `window.print()` langsung pada window utama. Selalu gunakan isolasi cetak iframe.
- [ ] Modal window selalu mengecek `if ($$("win_id")) $$("win_id").destructor()`.
- [ ] Tidak ada `width: "xx%"` pada `cols: [...]`. Selalu gunakan `gravity: xx`.
- [ ] Datatable dinamis selalu memiliki `scroll: "y"` dan container aksi di bawahnya memiliki `height` tetap.
- [ ] Nilai nominal Rupiah selalu diformat rapi dengan `formatRupiah()`.
- [ ] Respon API diverifikasi kelengkapannya sebelum memanggil fungsi berikutnya.
