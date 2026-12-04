import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
const immutable=['sources','students','external_ids','classes','memberships','entitlements','rosters','roster_entries','periods','journals','journal_cells','journal_reports','verified_journals','imports','receipts','audit'];
export function openDatabase(path) {
  const db=new DatabaseSync(path,{enableForeignKeyConstraints:true,allowExtension:false});
  try {
    db.exec('PRAGMA busy_timeout=5000; PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA trusted_schema=OFF;');
    transaction(db,()=>{
      const v=db.prepare('PRAGMA user_version').get().user_version;
      if(v===0){
        db.exec(readFileSync(new URL('./migrations/001_sqlite.sql',import.meta.url),'utf8'));
        for(const table of immutable) for(const operation of ['UPDATE','DELETE']){
          db.exec('CREATE TRIGGER immutable_'+table+'_'+operation.toLowerCase()+' BEFORE '+operation+' ON '+table+" BEGIN SELECT RAISE(ABORT,'IMMUTABLE_HISTORY'); END");
        }
        db.exec('PRAGMA user_version=1');
      }
      if(v===0||v===1){
        db.exec(readFileSync(new URL('./migrations/002_journal_issues.sql',import.meta.url),'utf8'));
        db.exec('PRAGMA user_version=2');
      }
      if(v<=2){
        db.exec(readFileSync(new URL('./migrations/003_exports.sql',import.meta.url),'utf8'));
        db.exec('PRAGMA user_version=3');
      }
      if(v<=3){
        db.exec(readFileSync(new URL('./migrations/004_global_target_identity.sql',import.meta.url),'utf8'));
        db.exec('PRAGMA user_version=4');
      }
      if(v<=4){
        db.exec(readFileSync(new URL('./migrations/005_xlsx_bindings.sql',import.meta.url),'utf8'));
        db.exec('PRAGMA user_version=5');
      }
      if(v<=5){
        db.exec(readFileSync(new URL('./migrations/006_folder_catalog.sql',import.meta.url),'utf8'));
        db.exec('PRAGMA user_version=6');
      }
      if(v<=6){
        db.exec(readFileSync(new URL('./migrations/007_source_registration_order.sql',import.meta.url),'utf8'));
        db.exec('PRAGMA user_version=7');
      }else if(v!==7)throw new Error('UNSUPPORTED_DATABASE_VERSION');
    });
    return db;
  }catch(e){db.close();throw e;}
}
export function transaction(db,fn) {
  db.exec('BEGIN IMMEDIATE');
  try{const value=fn();db.exec('COMMIT');return value;}
  catch(e){try{db.exec('ROLLBACK');}catch{}throw e;}
}
