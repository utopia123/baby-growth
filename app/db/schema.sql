-- ===========================================================
-- 孩子成长记录应用 · 完整 DDL（DESIGN §3.1，10 表 + FTS5 + 索引）
-- 说明：连接级 PRAGMA 见 app/db/connection.py；库级 journal_mode=WAL 见 init_db.py
-- ===========================================================

-- ============ 1. 儿童档案 ============
CREATE TABLE IF NOT EXISTS children (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    name              TEXT    NOT NULL,
    birth_date        TEXT    NOT NULL,                       -- ISO YYYY-MM-DD
    sex               TEXT    NOT NULL CHECK (sex IN ('M','F')),
    is_preterm        INTEGER NOT NULL DEFAULT 0 CHECK (is_preterm IN (0,1)),
    gestational_weeks INTEGER,                                -- 出生孕周，如 32（足月=40）
    due_date          TEXT,                                   -- 预产期 ISO YYYY-MM-DD（矫正月龄备选）
    created_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now')),
    updated_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now'))
);

-- ============ 2. 生长记录（(child_id, measured_at) 唯一） ============
CREATE TABLE IF NOT EXISTS growth_records (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    child_id               INTEGER NOT NULL REFERENCES children(id) ON DELETE CASCADE,
    measured_at            TEXT    NOT NULL,                   -- ISO YYYY-MM-DD
    weight_kg              REAL    CHECK (weight_kg IS NULL OR weight_kg > 0),
    length_cm              REAL    CHECK (length_cm IS NULL OR length_cm > 0),
    head_circumference_cm  REAL    CHECK (head_circumference_cm IS NULL OR head_circumference_cm > 0),
    notes                  TEXT,
    created_at             TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now')),
    updated_at             TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now')),
    UNIQUE (child_id, measured_at)
);
CREATE INDEX IF NOT EXISTS idx_growth_child_measured ON growth_records(child_id, measured_at);

-- ============ 3. 大事记 =========---
CREATE TABLE IF NOT EXISTS milestones (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    child_id    INTEGER NOT NULL REFERENCES children(id) ON DELETE CASCADE,
    occurred_at TEXT    NOT NULL,                             -- ISO YYYY-MM-DD
    title       TEXT    NOT NULL,
    category    TEXT    NOT NULL DEFAULT '成长',              -- 里程碑/成长/其它
    description TEXT,                                         -- 富文本 HTML（前端渲染须 sanitize）
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now')),
    updated_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_milestone_child_occurred ON milestones(child_id, occurred_at DESC);

-- ============ 4. 照片（软删除 + sha256 去重 + GPS 标记） ============
CREATE TABLE IF NOT EXISTS photos (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    child_id     INTEGER REFERENCES children(id) ON DELETE SET NULL,  -- 可空：合影/未归属
    file_path    TEXT    NOT NULL,                             -- 相对 /data/photos/：originals/YYYY/MM/<name>
    thumb_path   TEXT    NOT NULL,                             -- 相对 /data/photos/：thumbs/YYYY/MM/<name>.webp
    taken_at     TEXT,                                         -- EXIF 拍摄时间；缺失用上传时刻
    sha256       TEXT    NOT NULL UNIQUE,                      -- 去重唯一索引（R-13）
    gps_stripped INTEGER NOT NULL DEFAULT 1 CHECK (gps_stripped IN (0,1)),
    deleted_at   TEXT,                                         -- 软删除（R-16）
    created_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_photo_child_taken ON photos(child_id, taken_at DESC);
CREATE INDEX IF NOT EXISTS idx_photo_deleted     ON photos(deleted_at);

-- ============ 5. 照片多态关联（entity_type + entity_id，无物理外键） ============
CREATE TABLE IF NOT EXISTS photo_links (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    photo_id    INTEGER NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
    entity_type TEXT    NOT NULL CHECK (entity_type IN ('milestone','growth','recipe')),
    entity_id   INTEGER NOT NULL,
    is_cover    INTEGER NOT NULL DEFAULT 0 CHECK (is_cover IN (0,1)),  -- 每实体至多 1 封面（service 保证）
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_plink_entity ON photo_links(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_plink_photo  ON photo_links(photo_id);

-- ============ 6. 食谱 ============
CREATE TABLE IF NOT EXISTS recipes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT    NOT NULL,
    min_age_months  INTEGER NOT NULL CHECK (min_age_months >= 0),
    max_age_months  INTEGER NOT NULL CHECK (max_age_months >= min_age_months),
    steps_json      TEXT    NOT NULL DEFAULT '[]',            -- JSON 数组字符串
    cover_photo_id  INTEGER REFERENCES photos(id) ON DELETE SET NULL,
    notes           TEXT,
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now')),
    updated_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_recipe_age ON recipes(min_age_months, max_age_months);

-- ============ 7. 食材 ============
CREATE TABLE IF NOT EXISTS recipe_ingredients (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id     INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    name          TEXT    NOT NULL,
    quantity      TEXT,
    allergen_flag INTEGER NOT NULL DEFAULT 0 CHECK (allergen_flag IN (0,1)),
    sort_order    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_ingredient_recipe ON recipe_ingredients(recipe_id);

-- ============ 8. WHO 参考带（P3/P50/P97，由 CSV seed） ============
CREATE TABLE IF NOT EXISTS who_reference (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sex         TEXT    NOT NULL CHECK (sex IN ('M','F')),
    age_months  INTEGER NOT NULL CHECK (age_months BETWEEN 0 AND 24),
    indicator   TEXT    NOT NULL CHECK (indicator IN ('weight','length','head_circumference')),
    p3          REAL    NOT NULL,
    p50         REAL    NOT NULL,
    p97         REAL    NOT NULL,
    UNIQUE (sex, age_months, indicator)
);

-- ============ 9. 百科版本 ============
CREATE TABLE IF NOT EXISTS encyclopedia_versions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    version       TEXT    NOT NULL UNIQUE,
    file_name     TEXT    NOT NULL,                            -- 相对 v/<version>/ 的文件名
    sha256        TEXT    NOT NULL,
    source_url    TEXT,                                        -- 版权来源
    chapter_count INTEGER NOT NULL DEFAULT 0,
    is_current    INTEGER NOT NULL DEFAULT 0 CHECK (is_current IN (0,1)),
    imported_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now'))
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_encyc_current
    ON encyclopedia_versions(is_current) WHERE is_current = 1;  -- 至多一个当前版本

-- ============ 10. 百科 FTS5 全文索引（trigram 支持中文子串） ============
CREATE VIRTUAL TABLE IF NOT EXISTS encyclopedia_fts USING fts5(
    chapter,                                                    -- ch01..ch16 / glossary / decisions / quickref
    anchor,                                                     -- 锚点，供深链 current.html#anchor
    title,
    content,
    tokenize = 'trigram'                                        -- SQLite >= 3.34；<3.34 由 init_db 回退 unicode61
);

-- ============ 11. schema 元信息（迁移） ============
CREATE TABLE IF NOT EXISTS schema_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
INSERT OR IGNORE INTO schema_meta(key,value) VALUES ('user_version','1');
