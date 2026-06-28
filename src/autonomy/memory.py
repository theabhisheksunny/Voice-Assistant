"""Cognitive Memory Engine - SQLite-backed persistent memory and knowledge graph system."""
import os
import sqlite3
import json
import time
import logging
from typing import Dict, List, Any, Optional, Tuple

logger = logging.getLogger(__name__)


class CognitiveMemory:
    """Manages multi-layered memory and a semantic engineering knowledge graph."""
    def __init__(self, persist_dir: str):
        self.persist_dir = persist_dir
        os.makedirs(self.persist_dir, exist_ok=True)
        self.db_path = os.path.join(self.persist_dir, "cognitive_memory.db")
        self._init_db()

    def _init_db(self):
        try:
            with sqlite3.connect(self.db_path) as conn:
                # 1. Standard Multi-Layer Memory Table
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS memory_layers (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        layer TEXT NOT NULL,
                        key TEXT NOT NULL,
                        value TEXT NOT NULL,
                        metadata TEXT,
                        timestamp REAL NOT NULL
                    )
                """)
                # 2. Knowledge Graph Tables
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS graph_nodes (
                        id TEXT PRIMARY KEY,
                        type TEXT NOT NULL,
                        properties TEXT NOT NULL,
                        timestamp REAL NOT NULL
                    )
                """)
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS graph_edges (
                        source TEXT NOT NULL,
                        target TEXT NOT NULL,
                        relationship TEXT NOT NULL,
                        properties TEXT,
                        timestamp REAL NOT NULL,
                        PRIMARY KEY (source, target, relationship)
                    )
                """)
                conn.execute("CREATE INDEX IF NOT EXISTS idx_layer_key ON memory_layers(layer, key)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_timestamp ON memory_layers(timestamp)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_source ON graph_edges(source)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_target ON graph_edges(target)")
                logger.info("Cognitive V3 Memory & Knowledge Graph DB initialized successfully.")
        except Exception:
            logger.exception("Failed to initialize cognitive memory V3 database.")

    def memorize(self, layer: str, key: str, value: Any, metadata: Optional[Dict[str, Any]] = None) -> bool:
        """Stores a fact or experience in a specified memory layer."""
        val_str = json.dumps(value)
        meta_str = json.dumps(metadata) if metadata else None
        now = time.time()
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO memory_layers (layer, key, value, metadata, timestamp)
                    VALUES (?, ?, ?, ?, ?)
                """, (layer.lower().strip(), key.strip(), val_str, meta_str, now))
                conn.commit()
            return True
        except Exception:
            logger.exception("Failed to store memory in layer '%s' with key '%s'", layer, key)
            return False

    def recall(self, layer: str, key: str) -> Optional[Any]:
        """Retrieves a specific value from a memory layer using its unique key."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT value FROM memory_layers 
                    WHERE layer = ? AND key = ? 
                    ORDER BY timestamp DESC LIMIT 1
                """, (layer.lower().strip(), key.strip()))
                row = cursor.fetchone()
                if row:
                    return json.loads(row[0])
        except Exception:
            logger.exception("Failed to recall memory from layer '%s' with key '%s'", layer, key)
        return None

    def recall_layer(self, layer: str, limit: int = 100) -> List[Dict[str, Any]]:
        """Retrieves all memories in a given memory layer, sorted by timestamp descending."""
        memories = []
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT key, value, metadata, timestamp FROM memory_layers 
                    WHERE layer = ? 
                    ORDER BY timestamp DESC LIMIT ?
                """, (layer.lower().strip(), limit))
                for row in cursor.fetchall():
                    memories.append({
                        "key": row[0],
                        "value": json.loads(row[1]),
                        "metadata": json.loads(row[2]) if row[2] else None,
                        "timestamp": row[3]
                    })
        except Exception:
            logger.exception("Failed to retrieve memory layer: %s", layer)
        return memories

    # --- Knowledge Graph Engine ---
    
    def add_node(self, node_id: str, node_type: str, properties: Dict[str, Any]) -> bool:
        """Adds or updates a node in the engineering knowledge graph."""
        prop_str = json.dumps(properties)
        now = time.time()
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO graph_nodes (id, type, properties, timestamp)
                    VALUES (?, ?, ?, ?)
                """, (node_id, node_type, prop_str, now))
                conn.commit()
            return True
        except Exception:
            logger.exception("Failed to add graph node: %s", node_id)
            return False

    def add_edge(self, source: str, target: str, relationship: str, properties: Optional[Dict[str, Any]] = None) -> bool:
        """Adds a directed connection between two engineering concepts/events in the knowledge graph."""
        prop_str = json.dumps(properties) if properties else None
        now = time.time()
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO graph_edges (source, target, relationship, properties, timestamp)
                    VALUES (?, ?, ?, ?, ?)
                """, (source, target, relationship, prop_str, now))
                conn.commit()
            return True
        except Exception:
            logger.exception("Failed to add graph connection edge: %s -> %s", source, target)
            return False

    def get_graph_stats(self) -> Dict[str, int]:
        """Returns total counts of nodes and edges in the active engineering knowledge graph."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                nodes = conn.execute("SELECT COUNT(*) FROM graph_nodes").fetchone()[0]
                edges = conn.execute("SELECT COUNT(*) FROM graph_edges").fetchone()[0]
                return {"nodes": nodes, "edges": edges}
        except Exception:
            return {"nodes": 0, "edges": 0}
            
    def record_improvement(self, problem: str, root_cause: str, candidates: List[str], chosen: str, affected_files: List[str], benchmark_results: Dict[str, Any], confidence: float, lessons: str, recommendations: str) -> bool:
        """Records a successful improvement, structuring it as a connected event path inside the Knowledge Graph."""
        now_ts = int(time.time())
        bug_node = f"bug_{now_ts}"
        cause_node = f"cause_{now_ts}"
        fix_node = f"fix_{now_ts}"
        
        self.add_node(bug_node, "Bug", {"problem": problem})
        self.add_node(cause_node, "RootCause", {"root_cause": root_cause})
        self.add_node(fix_node, "ChosenFix", {
            "chosen_solution": chosen,
            "candidates": candidates,
            "affected_files": affected_files,
            "benchmark_results": benchmark_results,
            "confidence_score": confidence,
            "lessons_learned": lessons,
            "recommendations": recommendations
        })
        
        # Connect nodes in the knowledge graph path: Bug -> RootCause -> ChosenFix
        self.add_edge(bug_node, cause_node, "caused_by")
        self.add_edge(cause_node, fix_node, "resolved_by")
        
        for file in affected_files:
            file_node = f"file_{os.path.basename(file)}"
            self.add_node(file_node, "SourceFile", {"path": file})
            self.add_edge(fix_node, file_node, "modified_file")
            
        return True
