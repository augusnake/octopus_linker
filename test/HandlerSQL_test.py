import unittest

from HandlerSQL import Row, Table, eColumnType, ColumnInfo


class TestHandlerSQL(unittest.TestCase):
    def setUp(self):
        self.table = Table("test_table",
            ColumnInfo(["id", "name", "value"], [eColumnType.INT, eColumnType.STRING, eColumnType.INT]),
            [
                [1, "alpha", 10],
                [2, "beta", 20],
            ],
        )

    def test_row_getters_and_len(self):
        row = Row("test", {"id": 0, "name": 1, "value": 2}, [1, "alpha", 10])

        self.assertEqual(row.get("id"), 1)
        self.assertEqual(row.get("name"), "alpha")
        self.assertEqual(row["value"], 10)
        self.assertEqual(len(row), 3)

    def test_table_accessors_and_basic_queries(self):
        self.assertEqual(self.table.get(0, "name"), "alpha")
        self.assertEqual(self.table[1].get("name"), "beta")
        self.assertEqual(self.table.getColumnsName(), ["id", "name", "value"])
        self.assertEqual(
            self.table.getColumnsType(),
            [eColumnType.INT, eColumnType.STRING, eColumnType.INT],
        )
        self.assertEqual(len(self.table), 2)
        self.assertEqual(self.table.getColumn("name"), ["alpha", "beta"])
        self.assertIn("name", str(self.table))

    def test_add_data_and_column_manipulation(self):
        self.table.addData([
            [3, "gamma", 30],
            [4, "delta", 40],
        ])
        self.assertEqual(len(self.table), 4)
        self.assertEqual(self.table.get(0, "name"), "alpha")
        self.assertEqual(self.table.get(2, "name"), "gamma")
        self.assertEqual(self.table.get(3, "value"), 40)

        self.table.addColumns(["active"], [eColumnType.INT], [[1, 0, 1, 0]])
        self.assertEqual(self.table.get(0, "active"), 1)
        self.assertEqual(self.table.getColumnsName()[-1], "active")

        with self.assertRaises(RuntimeError):
            self.table.addColumns(["active"], [eColumnType.INT], [[1, 0, 1, 0]])

        self.table.removeColumn("name")
        self.assertNotIn("name", self.table.getColumnsName())
        self.assertEqual(self.table.getColumn("value"), [10, 20, 30, 40])
        self.assertEqual(self.table[1]["active"], 0)

        with self.assertRaises(RuntimeError):
            self.table.removeColumn("missing")

    def test_subtable_filters_by_id(self):
        sub = self.table.keepRows('id', [2])

        self.assertEqual(len(sub), 1)
        self.assertEqual(sub.get(0, "id"), 2)
        self.assertEqual(sub.getColumnsName(), ["id", "name", "value"])


    def test_shortname(self):
        self.assertEqual(self.table.shortName('pcb'), 'pcb')
        self.assertEqual(self.table.shortName('pcb_'), 'p')
        self.assertEqual(self.table.shortName('_pcb'), 'p')
        self.assertEqual(self.table.shortName('_pcb_'), 'p')
        self.assertEqual(self.table.shortName('pcb_e'), 'pe')
        self.assertEqual(self.table.shortName('a_pcb_e'), 'ape')
        self.assertEqual(self.table.shortName('are_pcb_ezz'), 'ape')
        self.assertEqual(self.table.shortName('aee_peecb_ezaze'), 'ape')
        self.assertEqual(self.table.shortName('paee_eecb_dezaze'), 'ped')

    def test_expand(self):
        aTable = Table("test_table_1",
                    ColumnInfo(["id_test_table", "name", "value"], [eColumnType.INT, eColumnType.STRING, eColumnType.INT]),
                    [
                        [1, "alpha", 10],
                        [2, "beta", 20],
                    ],
                )
        aTable.expand(self.table, 'id_test_table', 'pf_')
        self.assertEqual(aTable.columnsInfo.getColumnsName(), ['name', 'value', 'pf_id', 'pf_name', 'pf_value'])
        self.assertEqual(aTable.rows[0], ["alpha", 10, 1, "alpha", 10])

    def test_expandAll(self):
        aTable = Table("test_table_1",
                    ColumnInfo(["id_test_table0", "id_test_able1", "name", "value"], [eColumnType.INT, eColumnType.STRING, eColumnType.INT]),
                    [
                        [1, 1, "alpha", 10],
                        [2, 2, "beta", 20],
                    ],
                )
        aTable.expandAll({'test_table0' : self.table, 'test_able1' : self.table})
        self.assertEqual(aTable.columnsInfo.getColumnsName(), ['name', 'value', 'tt__id', 'tt__name', 'tt__value', 'ta__id', 'ta__name', 'ta__value'])
        self.assertEqual(aTable.rows[0], ["alpha", 10, 1, "alpha", 10, 1, "alpha", 10])
