import {bitRows} from './layout.mjs';

const BIT_WIDTH = 52;
const colors = {number:'#DBEAFE', bits:'#FEF3C7', array:'#DCFCE7', struct:'#EDE9FE'};
const escape = value => String(value).replaceAll('&','&amp;').replaceAll('<','&lt;')
  .replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll('\\','&#92;').replace(/\s+/g,' ');
const hex = byte => '0x' + byte.toString(16).toUpperCase().padStart(2,'0');
const offset = n => n === null ? '?' : hex(Math.floor(n/8)) + (n%8 ? ' + '+n%8+'b' : '');
const size = n => n === null ? '?' : n%8 ? n+'b' : n/8+' B ('+n+'b)';
const cells = values => values.map(value => '<TD>'+escape(value)+'</TD>').join('');

export function diagram(root, headings, expanded) {
  const links = [];
  const lines = ['digraph record { graph [bgcolor="transparent" rankdir=LR]; node [shape=plain fontname="Helvetica" fontsize=11]; edge [color="#756698" arrowsize=0.65];'];
  let serial = 0;
  function node(type) {
    const key = 'n' + serial++;
    const packed = type.fields.length && type.fields.every(f => f.bit && f.size && f.offset !== null);
    const columns = packed ? 9 : 4;
    let table = '<TABLE BORDER="0" CELLBORDER="1" COLOR="#736C76" CELLSPACING="0" CELLPADDING="5" BGCOLOR="white">';
    table += '<TR><TD COLSPAN="'+columns+'" BGCOLOR="#EEEAF0"><B>'+escape(type.name)+' · '+size(type.width)+'</B></TD></TR>';
    function link(field) {
      const index = links.push({field, type:type.name}) - 1;
      const hint = [field.id, offset(field.offset), size(field.size), field.doc].filter(Boolean).join(' · ');
      return ' HREF="#ksy-'+index+'" TOOLTIP="'+escape(hint)+'" BGCOLOR="'+colors[field.kind]+'"';
    }
    if (packed) {
      table += '<TR><TD>HEX</TD>';
      for (let i=7;i>=0;i--) table += '<TD WIDTH="'+BIT_WIDTH+'" HEIGHT="24" FIXEDSIZE="TRUE">'+i+'</TD>';
      table += '</TR>';
      for (const [byte,row] of bitRows(type.fields)) {
        table += '<TR><TD>'+hex(byte)+'</TD>';
        for (let i=0;i<row.length;) {
          const field = row[i];
          let end = i+1;
          while (end < row.length && row[end] === field) end++;
          const span = end-i;
          const id = field?.id || '–';
          const label = id.length > span*6 ? id.slice(0,span*5)+'…' : id;
          table += '<TD COLSPAN="'+span+'" WIDTH="'+span*BIT_WIDTH+'" HEIGHT="26" FIXEDSIZE="TRUE"'+
            (field ? link(field) : ' BGCOLOR="#E5E7EB"')+'>'+escape(label)+'</TD>';
          i = end;
        }
        table += '</TR>';
      }
    } else {
      table += '<TR>'+cells(headings)+'</TR>';
      type.fields.forEach((field,i) => {
        const port = 'p'+i;
        const repeat = field.count === 1 ? '' : ' × '+(field.count ?? '?')+' ('+size(field.width)+')';
        table += '<TR>'+cells([offset(field.offset)])+'<TD PORT="'+port+'"'+link(field)+'>'+
          escape(field.id)+'</TD>'+cells([field.label+repeat,size(field.size)])+'</TR>';
        if (field.child && expanded) lines.push(key+':'+port+':e -> '+node(field.child)+':w;');
      });
    }
    lines.push(key+' [label=<'+table+'</TABLE>>];');
    return key;
  }
  node(root);
  return {dot:lines.join('\n')+'}', links};
}
