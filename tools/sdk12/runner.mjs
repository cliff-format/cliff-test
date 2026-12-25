import {createInterface} from "node:readline";
import {once} from "node:events";
import {parse,serialize,resolveEntry,hasErrors,validateDocument} from "../../../cliff-js/packages/core/dist/index.js";

for await (const line of createInterface({input: process.stdin, crlfDelay:Infinity})){
  const doc = parse(JSON.parse(line));
  const issues=validateDocument(doc);
  if(hasErrors(issues))throw new Error(JSON.stringify(issues));
  const entries=[];
  let last;
  for(const group of doc.groups)for(const entry of group.entries){
    const fields=resolveEntry(doc,group,entry);
    entries.push([group.path,entry.id,entry.source,entry.target,entry.status,fields.format,
      fields.type,fields.context,fields.emotion,fields.maxWidth]);
    last=entry;
  }
  const original=serialize(doc);
  last.source+=" [v2]";
  const edited=serialize(doc);
  if(serialize(parse(edited))!==edited)throw new Error("Unstable edit");
  if(!process.stdout.write(JSON.stringify({entries,original,edited})+"\n"))await once(process.stdout,"drain");
}
