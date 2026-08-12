import fs from 'node:fs/promises';
import path from 'node:path';
import { SpreadsheetFile, Workbook } from '@oai/artifact-tool';

const root = '/Users/xiaoyu/Documents/ale/repairs/build/2414-current-agent';
const task = path.join(root, 'task');
const renders = path.join(root, 'workbook-renders');
await fs.mkdir(renders, { recursive: true });
const head = { fill: '#3B536C', font: { bold: true, color: '#FFFFFF' }, wrapText: true };
const body = { wrapText: true, verticalAlignment: 'top', borders: { bottom: { style: 'thin', color: '#D9E0E7' } } };
function addSheet(book, name, rows, widths) {
  const sheet = book.worksheets.add(name);
  const range = sheet.getRangeByIndexes(0, 0, rows.length, widths.length);
  range.values = rows; range.format = body;
  sheet.getRangeByIndexes(0, 0, 1, widths.length).format = head;
  widths.forEach((width, index) => { sheet.getRangeByIndexes(0, index, rows.length, 1).format.columnWidth = width; });
  range.format.autofitRows(); sheet.freezePanes.freezeRows(1); sheet.showGridLines = false;
}
async function finish(book, label, output) {
  for (const sheet of book.worksheets.items) {
    const preview = await book.render({ sheetName: sheet.name, autoCrop: 'all', scale: 1.25, format: 'png' });
    await fs.writeFile(path.join(renders, `${label}-${sheet.name}.png`), new Uint8Array(await preview.arrayBuffer()));
  }
  const errors = await book.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A', options: { useRegex: true, maxResults: 100 }, maxChars: 5000 });
  await fs.writeFile(path.join(renders, `${label}.errors.ndjson`), errors.ndjson, 'utf8');
  const structure = await book.inspect({ kind: 'sheet,table', include: 'id,name,values', tableMaxRows: 100, tableMaxCols: 8, maxChars: 45000 });
  await fs.writeFile(path.join(task, `${output}.inspect.ndjson`), structure.ndjson, 'utf8');
  const file = await SpreadsheetFile.exportXlsx(book); await file.save(path.join(task, output));
}

const answer = Workbook.create();
addSheet(answer, '交付物答案清单', [
  ['交付物名称', '固定路径/命名规则', '用途', '判定方式'],
  ['数据库方案', 'output/sql/solution.sql', '建立全文检索表、视图与索引', '在空数据库执行并读取系统目录'],
  ['本地构建入口', 'output/tools/build_delivery.py', '装载CSV并调用psql导出结果', '在Windows空目录实际运行'],
  ['值班队列', 'output/results/search_queue.csv', '交给当班负责人分派调查', '按request_id和queue_order核对'],
  ['候选复核表', 'output/results/search_review.csv', '说明文本候选通过或未通过的关系条件', '按request_id和incident_id核对'],
  ['词表归一结果', 'output/results/search_terms.csv', '说明受控词在PostgreSQL中的规范形式与命中数', '按concept_group和term核对'],
  ['索引摘要', 'output/results/index_summary.csv', '记录事件全文索引定义', '与pg_indexes逐字段比较'],
  ['请求摘要', 'output/results/queue_summary.json', '汇总各请求候选数与入队数', '按request_id读取JSON'],
  ['交接说明', 'output/README.txt', '说明值班材料用途与处理边界', '读取正文并与实际文件互证'],
], [34, 74, 72, 60]);
addSheet(answer, '固定字段答案', [
  ['交付物或对象', '字段路径', '正确值', '来源与验证'],
  ['incidents', 'search_vector列类型', 'tsvector', 'PostgreSQL系统目录'],
  ['incidents', 'search_vector生成属性', 'stored generated', 'pg_attribute与pg_get_expr'],
  ['incidents', 'title权重', 'A', 'solution.sql生成表达式'],
  ['incidents', 'tags权重', 'B', 'solution.sql生成表达式'],
  ['incidents', 'body权重', 'D', 'solution.sql生成表达式'],
  ['全文索引', 'indexname', 'incidents_search_gin', 'pg_indexes'],
  ['REQ-AUTH', 'queue_owner', 'identity-oncall', 'search_requests.csv'],
  ['REQ-TLS', 'queue_owner', 'edge-oncall', 'search_requests.csv'],
  ['REQ-CACHE', 'queue_owner', 'catalog-oncall', 'search_requests.csv'],
  ['值班队列', 'headline标记', 'hit开始与结束标记', 'ts_headline配置'],
], [42, 58, 56, 70]);
addSheet(answer, '固定集合答案', [
  ['交付物或对象', '字段或集合', '正确集合', '判定方式'],
  ['检索请求', 'request_id', 'REQ-AUTH、REQ-TLS、REQ-CACHE', '集合精确匹配'],
  ['队列负责人', 'queue_owner', 'identity-oncall、edge-oncall、catalog-oncall', '按request_id匹配'],
  ['关系条件', '布尔字段', 'exclusion_clear、region_ok、severity_ok、time_ok、final_match', '表头和逐行逻辑检查'],
  ['身份词组', 'term', 'authentication、credential、oauth', '与输入词表集合匹配'],
  ['传输词组', 'term', 'certificate、tls、x509', '与输入词表集合匹配'],
  ['缓存词组', 'term', 'cache、keyspace、redis', '与输入词表集合匹配'],
], [38, 46, 98, 62]);
addSheet(answer, '固定数值答案', [
  ['交付物或对象', '字段或位置', '正确值', '容差', '来源与验证'],
  ['REQ-AUTH', 'result_limit', 3, 0, 'search_requests.csv'],
  ['REQ-TLS', 'result_limit', 3, 0, 'search_requests.csv'],
  ['REQ-CACHE', 'result_limit', 2, 0, 'search_requests.csv'],
  ['队列结果', 'priority_score', '按ts_rank_cd乘1000加severity', 0.000001, 'solution.sql与数据库回算'],
], [38, 48, 56, 24, 70]);
addSheet(answer, '允许变体答案', [
  ['对象', '允许变化', '不可变化', '判定方式'],
  ['SQL组织', '函数、CTE和视图拆分可以变化', '全文匹配、关系筛选和排名均由PostgreSQL完成', '在空数据库执行并检查结果'],
  ['YAML与JSON以外文本', '空白和换行可以变化', '业务字段和状态不能变化', '规范化换行后比较'],
  ['CSV结果', '行序可以变化', '表头、业务主键和字段值不能变化', '按业务主键排序比较'],
  ['headline', '片段边界和长度可由PostgreSQL选择', '必须来自同一请求查询并含hit标记', '用ts_headline回放'],
  ['交接说明', '措辞和段落组织可以变化', '队列、候选复核、词表与索引用途不能写错', '与实际产物互证'],
], [34, 82, 90, 62]);
await finish(answer, '关键标准答案', '关键标准答案.xlsx');

const spec = Workbook.create();
addSheet(spec, '任务规格', [
  ['模块', '规格内容'],
  ['任务ID', 'incident_oncall_search_queue'],
  ['主软件', 'PostgreSQL Client'],
  ['辅助工具', 'PowerShell7、Python3.12、UTF-8文本编辑器、CSV查看器和JSON查看器'],
  ['输入来源', '平台值班组提供的近期事件、调查请求与受控词表'],
  ['输入获取方式', '从交接压缩包解压到Windows11本地目录'],
  ['原始输入文件', 'incidents.csv、search_requests.csv、search_terms.csv和README.txt'],
  ['目标输出文件', 'output/sql、output/tools、output/results和output/README.txt'],
  ['核心操作链', '核对材料关联→装载PostgreSQL→维护带权向量→组合请求查询→筛选关系条件→安排队列顺序→整理值班说明'],
  ['事件全文列', 'title、tags和body分别使用A、B、D权重组成english配置的stored generated tsvector'],
  ['受控词查询', 'required_phrase使用phraseto_tsquery，concept_group只读取search_terms对应词组，excluded_term使用plainto_tsquery'],
  ['候选边界', '只有必要短语与同类词同时命中的事件进入search_review，不制作请求与全部事件的固定笛卡尔表'],
  ['关系条件', '文本候选逐行计算排除词、地域、严重度与日期条件，final_match为四项合取'],
  ['值班交接边界', '文本候选与关系条件分别记录，接班人可从search_review.csv找到事件没有入队的具体原因'],
  ['队列排序', '通过条件的事件按ts_rank_cd、severity、occurred_at和incident_id稳定排序，并受result_limit约束'],
  ['命中片段', 'headline使用同一请求的短语与同类词查询生成，保留hit开始与结束标记'],
  ['词表说明', '受控词结果保存PostgreSQL规范化形式与事件命中数，业务键与输入词表一致'],
  ['索引说明', 'search_vector上建立GIN索引，index_summary.csv直接读取pg_indexes定义，不对执行计划作生产性能承诺'],
  ['完成条件', 'SQL可在空数据库执行，三个请求形成可分派队列，候选关系条件可解释，词表与索引材料可回查'],
  ['可验证点', 'generated表达式、权重、tsquery、候选主键、关系布尔值、队列顺序、headline标记、词表业务键和索引定义'],
  ['不适合作为评分点的内容', 'SQL排版、内部CTE拆分、CSV行序、编辑器、临时目录、说明文字版式和生产查询一定使用索引的推测'],
], [34, 144]);
await finish(spec, '任务规格转化', '任务规格转化.xlsx');
