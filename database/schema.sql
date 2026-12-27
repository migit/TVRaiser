CREATE TABLE IF NOT EXISTS sensor_readings (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  device_id VARCHAR(64) NOT NULL,
  temp_c DECIMAL(5,2) NOT NULL,
  level_pct TINYINT UNSIGNED NOT NULL,
  token_sha256 CHAR(64) NOT NULL,
  recorded_at DATETIME NOT NULL,
  INDEX idx_device_recorded (device_id, recorded_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
