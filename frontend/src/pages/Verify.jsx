import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Verify() {
  const [data, setData] = useState({ truth: "映射", rows: [], events: [] });
  const [err, setErr] = useState("");
  const [fabLba, setFabLba] = useState(8);
  const [readLba, setReadLba] = useState(8);
  const [readout, setReadout] = useState(null);

  const load = () =>
    api("/核读")
      .then(setData)
      .catch((e) => setErr(e.message));

  useEffect(() => {
    load();
  }, []);

  const refresh = async () => {
    setErr("");
    try {
      setData(await api("/核读/刷新", { method: "POST", body: "{}" }));
    } catch (e) {
      setErr(e.message);
    }
  };

  const chooseTruth = async (truth) => {
    setErr("");
    try {
      await api("/核读/真源", { method: "PUT", body: JSON.stringify({ truth }) });
      await load();
    } catch (e) {
      setErr(e.message);
    }
  };

  const fabricate = async () => {
    setErr("");
    try {
      await api("/核读/造块空", {
        method: "POST",
        body: JSON.stringify({ lba: Number(fabLba) }),
      });
      await refresh();
    } catch (e) {
      setErr(e.message);
    }
  };

  const readOut = async () => {
    setErr("");
    try {
      const row = await api("/读写/读出", {
        method: "POST",
        body: JSON.stringify({ lba: Number(readLba) }),
      });
      setReadout(row);
    } catch (e) {
      setErr(e.message);
    }
  };

  const truth = data.truth;

  return (
    <section className="sheet">
      <h2>核读</h2>

      <div className="form-line">
        <span className="lbl">核读真源（一次只听一种）：</span>
        <button
          data-testid="truth-map"
          className={truth === "映射" ? "" : "ghost"}
          onClick={() => chooseTruth("映射")}
        >
          听映射
        </button>
        <button
          data-testid="truth-block"
          className={truth === "块字节" ? "" : "ghost"}
          onClick={() => chooseTruth("块字节")}
        >
          听块字节
        </button>
        <span className="tag" data-testid="truth-current">
          当前真源：{truth}
        </span>
      </div>

      <div className="form-line">
        <button data-testid="verify-refresh" onClick={refresh}>
          刷新投影
        </button>
        <input
          type="number"
          min="0"
          value={fabLba}
          onChange={(e) => setFabLba(e.target.value)}
        />
        <button className="ghost" data-testid="fabricate-empty" onClick={fabricate}>
          造代次加块空（逻辑号）
        </button>
      </div>

      <div className="form-line">
        <span className="lbl">读写读出（同屏对拍）：</span>
        <input
          type="number"
          min="0"
          value={readLba}
          onChange={(e) => setReadLba(e.target.value)}
        />
        <button className="ghost" onClick={readOut}>
          读出
        </button>
        {readout && (
          <span className="tag" data-testid="readout">
            逻{readout.lba}→物{readout.phys_no}·第{readout.generation}代·{readout.align}·
            {readout.kind}·{readout.payload || "空"}
          </span>
        )}
      </div>

      {err && <p className="err" data-testid="verify-err">{err}</p>}

      <table>
        <thead>
          <tr>
            <th>逻辑号</th>
            <th>映射（物理号·代次·对齐）</th>
            <th>盘面（块种·字节）</th>
            <th>投影状态</th>
            <th>错账</th>
            <th>投影文案（可反推真源）</th>
          </tr>
        </thead>
        <tbody>
          {data.rows.map((r) => (
            <tr key={r.lba} className={r.contradict ? "row-bad" : ""}>
              <td>{r.lba}</td>
              <td>
                物{r.phys_no}·第{r.generation}代·{r.map_align}
              </td>
              <td>
                {r.block_kind}·
                <span className={r.has_bytes ? "byte-on" : "byte-off"}>
                  {r.has_bytes ? "字节有" : "字节空"}
                </span>
              </td>
              <td>
                <span
                  className={`badge ${r.state === "有字节" ? "badge-ok" : "badge-wait"}`}
                  data-testid={`state-${r.lba}`}
                >
                  {r.state}
                </span>
              </td>
              <td>
                {r.contradict ? (
                  <span className="badge badge-bad" data-testid={`contradict-${r.lba}`}>
                    映射与盘面打架
                  </span>
                ) : (
                  <span className="muted">账平</span>
                )}
              </td>
              <td className="proj-text">{r.projection}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3>核读事件流水（半截/迁写/读回）</h3>
      <table>
        <thead>
          <tr><th>种类</th><th>引用</th><th>投影</th><th>时间</th></tr>
        </thead>
        <tbody>
          {data.events.map((e) => (
            <tr key={e.id}>
              <td>{e.kind}</td><td>{e.ref_id ?? ""}</td><td>{e.projection}</td><td>{e.at}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
