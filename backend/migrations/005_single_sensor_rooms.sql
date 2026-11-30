-- Retire the redundant channels of the two physical room nodes.
-- Keep metadata, readings, and alert history; leave stored sample sites unchanged.
UPDATE sensor SET enabled=0, validation_group=NULL
WHERE (node_id='NODE001' AND sensor_id IN ('N1_TEMP02','N1_HUM02','N1_SMK02'))
   OR (node_id='NODE002' AND sensor_id IN ('N2_TEMP02','N2_HUM02','N2_SMK02'));
UPDATE sensor SET validation_group=NULL
WHERE node_id IN ('NODE001','NODE002');
UPDATE sensor SET model='DHT11'
WHERE (node_id='NODE001' AND sensor_id IN ('N1_TEMP01','N1_HUM01'))
   OR (node_id='NODE002' AND sensor_id IN ('N2_TEMP01','N2_HUM01'));
