// Run by the neo4j-init service after each import.
CREATE CONSTRAINT resource_uri IF NOT EXISTS FOR (n:Resource) REQUIRE n.uri IS UNIQUE;
CREATE INDEX resource_key IF NOT EXISTS FOR (n:Resource) ON (n.key);
CREATE INDEX country_tag IF NOT EXISTS FOR (n:Country) ON (n.tag);
CREATE INDEX province_id IF NOT EXISTS FOR (n:Province) ON (n.provinceId);
CREATE INDEX modifier_key IF NOT EXISTS FOR (n:ModifierKey) ON (n.key);
CREATE FULLTEXT INDEX resource_name IF NOT EXISTS FOR (n:Resource) ON EACH [n.name];
