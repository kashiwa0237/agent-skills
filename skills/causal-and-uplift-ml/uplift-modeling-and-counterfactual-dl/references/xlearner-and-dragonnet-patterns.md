# RF X-Learner 与 PyTorch DragonNet / TARNet 生产级代码模板

## 目录
1. [scikit-uplift 常见 API 避坑速查](#1-scikit-uplift-常见-api-避坑速查)
2. [高概率校准随机森林 X-Learner 标准实现](#2-高概率校准随机森林-x-learner-标准实现)
3. [PyTorch TARNet / DragonNet（1:1 组间平衡 + 早停验证集回滚）标准实现](#3-pytorch-tarnet--dragonnet11-组间平衡--早停验证集回滚标准实现)

---

## 1. scikit-uplift 常见 API 避坑速查

- **`TwoModels` 的 `method` 参数**：在 `sklift.models.TwoModels` 中，标准独立双模型（T-Learner）的参数名必须写 **`method="vanilla"`**（支持列表仅为 `['vanilla', 'ddr_control', 'ddr_treatment']`，切勿误写 `"two_independent"`，且 `estimator_trmnt` 与 `estimator_ctrl` 必须是两个不同内存地址的估计器实例）。
- **统一训练/测试切分分层键**：切分 70/30 留出测试集时，必须按 `treatment + "_" + visit + "_" + conversion` 拼接联合分层键 `stratify=strat_key`，锁死两组在稀疏转化上的基线一致性。

---

## 2. 高概率校准随机森林 X-Learner 标准实现

```python
import numpy as np
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor


def fit_predict_rf_x_learner(
    X_train: np.ndarray,
    t_train: np.ndarray,
    y_train: np.ndarray,
    X_test: np.ndarray,
    seed: int = 42,
) -> np.ndarray:
    """专为偏斜分流（如 85:15）实验设计的两阶段随机森林 X-Learner（禁用 balanced 类别权重以保护概率校准）。"""
    clf_cfg = dict(
        n_estimators=300,
        max_depth=12,
        min_samples_leaf=100,
        max_features="sqrt",
        n_jobs=-1,
    )
    reg_cfg = dict(
        n_estimators=200,
        max_depth=10,       # 二阶段收紧树深以滤除单次伯努利残差噪声
        min_samples_leaf=80,
        max_features="sqrt",
        n_jobs=-1,
    )

    m1 = t_train == 1
    m0 = t_train == 0

    # Stage 1: 分组拟合校准后的条件响应概率模型
    mu1 = RandomForestClassifier(random_state=seed + 1, **clf_cfg).fit(X_train[m1], y_train[m1])
    mu0 = RandomForestClassifier(random_state=seed + 2, **clf_cfg).fit(X_train[m0], y_train[m0])

    # Stage 2: 交叉预测反事实结果，构造连续伪处理效应残差 D1, D0
    d1 = y_train[m1] - mu0.predict_proba(X_train[m1])[:, 1]
    d0 = mu1.predict_proba(X_train[m0])[:, 1] - y_train[m0]

    # Stage 3: 用连续回归森林分别学习两组 CATE 分支
    tau1 = RandomForestRegressor(random_state=seed + 3, **reg_cfg).fit(X_train[m1], d1)
    tau0 = RandomForestRegressor(random_state=seed + 4, **reg_cfg).fit(X_train[m0], d0)

    # Stage 4: 按倾向得分 g(x) = P(T=1) 融合（大实验组时高权重压在由 mu1 背书的 tau0 上！）
    g_propensity = float(t_train.mean())
    return g_propensity * tau0.predict(X_test) + (1.0 - g_propensity) * tau1.predict(X_test)
```

---

## 3. PyTorch TARNet / DragonNet（1:1 组间平衡 + 早停验证集回滚）标准实现

```python
import numpy as np
import torch
import torch.nn as nn
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, TensorDataset


class CounterfactualNet(nn.Module):
    """共享底层表征反事实网络：use_dragon=False 为双头 TARNet，True 为三头倾向正则 DragonNet。"""

    def __init__(self, in_dim: int, use_dragon: bool = True):
        super().__init__()
        self.use_dragon = use_dragon
        self.shared = nn.Sequential(
            nn.Linear(in_dim, 128),
            nn.BatchNorm1d(128),
            nn.ELU(),
            nn.Dropout(0.15),
            nn.Linear(128, 64),
            nn.BatchNorm1d(64),
            nn.ELU(),
            nn.Dropout(0.10),
        )
        self.head_y0 = nn.Sequential(nn.Linear(64, 32), nn.ELU(), nn.Linear(32, 1))
        self.head_y1 = nn.Sequential(nn.Linear(64, 32), nn.ELU(), nn.Linear(32, 1))
        self.head_t = nn.Linear(64, 1) if use_dragon else None

    def forward(self, x: torch.Tensor):
        phi = self.shared(x)
        l0 = self.head_y0(phi).squeeze(-1)
        l1 = self.head_y1(phi).squeeze(-1)
        lt = self.head_t(phi).squeeze(-1) if self.use_dragon else None
        return l0, l1, lt


def train_predict_counterfactual_dl(
    X_train_full: np.ndarray,
    t_train_full: np.ndarray,
    y_train_full: np.ndarray,
    X_test: np.ndarray,
    use_dragon: bool = True,
    alpha_propensity: float = 0.20,
    batch_size: int = 4096,
    max_epochs: int = 25,
    patience: int = 4,
    seed: int = 42,
) -> np.ndarray:
    """从训练集独立切分 15% 早停验证集，训练 TARNet/DragonNet 并输出测试集个体增益预测。"""
    torch.manual_seed(seed)
    np.random.seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    # 1. 独立切出 15% 早停验证集（严禁触碰 X_test！）
    strat = [f"{int(t)}_{int(y)}" for t, y in zip(t_train_full, y_train_full)]
    X_tr, X_val, t_tr, t_val, y_tr, y_val = train_test_split(
        X_train_full, t_train_full, y_train_full, test_size=0.15, random_state=seed, stratify=strat
    )

    # 2. 标准化器仅在训练子集 X_tr 上 fit，严防均值方差泄漏
    scaler = StandardScaler()
    X_tr_s = scaler.fit_transform(X_tr).astype(np.float32)
    X_val_s = scaler.transform(X_val).astype(np.float32)
    X_te_s = scaler.transform(X_test).astype(np.float32)

    p_t1 = float(np.clip(t_tr.mean(), 1e-4, 1.0 - 1e-4))
    p_t0 = 1.0 - p_t1

    loader = DataLoader(
        TensorDataset(
            torch.from_numpy(X_tr_s),
            torch.from_numpy(t_tr.astype(np.float32)),
            torch.from_numpy(y_tr.astype(np.float32)),
        ),
        batch_size=batch_size,
        shuffle=True,
    )
    Xv_t = torch.from_numpy(X_val_s).to(device)
    tv_t = torch.from_numpy(t_val.astype(np.float32)).to(device)
    yv_t = torch.from_numpy(y_val.astype(np.float32)).to(device)

    model = CounterfactualNet(in_dim=X_tr_s.shape[1], use_dragon=use_dragon).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, mode="min", factor=0.5, patience=2)
    bce = nn.BCEWithLogitsLoss(reduction="none")

    best_val = float("inf")
    best_state = None
    bad_epochs = 0

    for _ in range(max_epochs):
        model.train()
        for xb, tb, yb in loader:
            xb, tb, yb = xb.to(device), tb.to(device), yb.to(device)
            opt.zero_grad()
            l0, l1, lt = model(xb)
            logit_obs = torch.where(tb > 0.5, l1, l0)
            # 1:1 组间逆倾向梯度平衡（不扭曲各头内部 Y 先验概率校准！）
            w_group = torch.where(tb > 0.5, 0.5 / p_t1, 0.5 / p_t0)
            loss = (bce(logit_obs, yb) * w_group).mean()
            if use_dragon and lt is not None:
                loss = loss + alpha_propensity * bce(lt, tb).mean()
            loss.backward()
            opt.step()

        # 早停验证集随堂考（只做前向预测，严禁更新梯度）
        model.eval()
        with torch.no_grad():
            l0_v, l1_v, _ = model(Xv_t)
            lv_obs = torch.where(tv_t > 0.5, l1_v, l0_v)
            wv = torch.where(tv_t > 0.5, 0.5 / p_t1, 0.5 / p_t0)
            val_loss = float((bce(lv_obs, yv_t) * wv).mean().item())

        sched.step(val_loss)
        if val_loss < best_val - 1e-6:
            best_val = val_loss
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            bad_epochs = 0
        else:
            bad_epochs += 1
            if bad_epochs >= patience:
                break

    if best_state is not None:
        model.load_state_dict(best_state)

    model.eval()
    with torch.no_grad():
        l0_te, l1_te, _ = model(torch.from_numpy(X_te_s).to(device))
        uplift_pred = (torch.sigmoid(l1_te) - torch.sigmoid(l0_te)).cpu().numpy()
    return uplift_pred
```
