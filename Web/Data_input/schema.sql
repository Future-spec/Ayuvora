CREATE DATABASE IF NOT EXISTS ayuvora;
USE ayuvora;
CREATE TABLE IF NOT EXISTS reports (
  id INT AUTO_INCREMENT PRIMARY KEY,
  report_date DATE NOT NULL,
  hospital VARCHAR(100) NOT NULL,
  area VARCHAR(100) NOT NULL,
  symptom VARCHAR(50) NOT NULL,
  cases INT UNSIGNED NOT NULL,
  UNIQUE KEY one_report (report_date, hospital, area, symptom)
);  
