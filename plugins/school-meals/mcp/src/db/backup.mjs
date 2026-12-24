import { backup, DatabaseSync } from 'node:sqlite';
import { openSync, closeSync, unlinkSync } from 'node:fs';
import { join } from 'node:path';
import { privateDirectory } from '../host.mjs';
export async function backupDatabase(db,directory,name){
  if(typeof name!=='string'||!/^[A-Za-z0-9_-]{1,80}\.sqlite$/.test(name))throw Error('INVALID_BACKUP_NAME');
  const path=join(privateDirectory(directory),name);
  // Exclusive file creation ensures a backup can never overwrite another
  // backup or the active database. SQLite backup reads a consistent snapshot.
  const fd=openSync(path,'wx',0o600);closeSync(fd);
  try{
    await backup(db,path);
    const copy=new DatabaseSync(path,{readOnly:true,enableForeignKeyConstraints:true});
    try{
      const integrity=copy.prepare('PRAGMA integrity_check').all(),fk=copy.prepare('PRAGMA foreign_key_check').all(),version=copy.prepare('PRAGMA user_version').get().user_version;
      if(integrity.length!==1||integrity[0].integrity_check!=='ok'||fk.length||version!==db.prepare('PRAGMA user_version').get().user_version)throw Error('BACKUP_VERIFICATION_FAILED');
      return {status:'verified',name,schemaVersion:version};
    }finally{copy.close();}
  }catch(e){try{unlinkSync(path);}catch{}throw e;}
}
