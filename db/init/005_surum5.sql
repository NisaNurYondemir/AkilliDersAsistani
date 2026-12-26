-- 5. sürüm: günlerin önceden hazırlanması ve yarım kalan işlerin kendiliğinden sürmesi.
-- Bu dosya tekrar tekrar çalıştırılabilir ve mevcut verileri korur; sunucu her açılışta çalıştırır.

alter table jobs add column if not exists auto boolean not null default false;              -- öğrenci istemeden başlatıldı
alter table jobs add column if not exists beat_at timestamptz not null default now();       -- işi yapan sunucunun son yaşam belirtisi
alter table jobs add column if not exists tries int not null default 0;                     -- yarım kalınca kaç kez yeniden başlatıldı
